"""Explicit, database-local import of the El Midan training fixture."""
import logging
from datetime import timedelta
from functools import partial
from threading import Thread

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.modules.registry import Registry

from ..demo.hypermarket import load

_logger = logging.getLogger(__name__)
JOB = 'enterprise-pulse-ai-odoo.market_demo_job'
ACTION = 'enterprise-pulse-ai-odoo.action_market_demo'
STEPS = {
    'catalog': ('recent', load.create_master),
    'recent': ('history', load.history),
    'history': ('done', load.extend_history),
}


def _try_lock(cr):
    # Same database-local lock as the shell loader. Never queue a second request.
    cr.execute("SELECT pg_try_advisory_xact_lock(hashtext('ep.training.hypermarket'))")
    return cr.fetchone()[0]


def _run_import(dbname, uid, company_id):
    """Each step owns its cursor. Only a reconciled step advances the checkpoint."""
    registry = Registry(dbname)
    try:
        for stage, (following, run) in STEPS.items():
            with registry.cursor() as cr:
                env = api.Environment(cr, uid, {'allowed_company_ids': [company_id]})
                if not env.user.active or not env.is_system() or company_id not in env.user.company_ids.ids:
                    raise AccessError(_('The requesting administrator no longer has access.'))
                load.validate_target(env)
                job = env.ref(JOB).sudo()
                if job.stage != stage or job.company_id.id != company_id or job.requested_by.id != uid:
                    return
                # The fixture creates stock, purchase, accounting and sales data as one operation.
                # Use a clean context for the company that the administrator confirmed.
                run(env(su=True))
                job.write({'stage': following})
                cr.commit()
    except Exception as exc:
        _logger.exception('Market demo import failed in %s during %s', dbname, stage)
        with registry.cursor() as cr:
            env = api.Environment(cr, uid, {})
            job = env.ref(JOB).sudo()
            if job.stage == stage and job.company_id.id == company_id and job.requested_by.id == uid:
                detail = str(exc) if isinstance(exc, (UserError, ValueError)) else _('See the Odoo server log for details.')
                job.write({'stage': 'failed', 'error': detail[:500]})
                cr.commit()


def _launch(dbname, uid, company_id):
    # The full fixture takes longer than an HTTP request or a normal cron run.
    # Never pass the request cursor, session or recordsets to the background thread.
    Thread(target=_run_import, args=(dbname, uid, company_id),
           name='enterprise-pulse.market-import', daemon=True).start()


class MarketJob(models.Model):
    _name = 'enterprise.market.job'
    _description = 'Hypermarket demo import progress'
    _rec_name = 'stage'

    stage = fields.Selection([
        ('idle', 'Ready'), ('catalog', '1 of 3 · Products and customers'),
        ('recent', '2 of 3 · Latest 90 days'), ('history', '3 of 3 · Earlier sales and stock'),
        ('done', 'Complete'), ('failed', 'Import stopped'),
    ], required=True, default='idle')
    requested_by = fields.Many2one('res.users')
    company_id = fields.Many2one('res.company')
    error = fields.Text()


class MarketDemo(models.TransientModel):
    _name = 'enterprise.market.demo'
    _description = 'Load Demo Market Data'

    database = fields.Char(compute='_compute_status')
    company_id = fields.Many2one('res.company', required=True, readonly=True, default=lambda self: self.env.company)
    confirmation = fields.Char(string='Type the database name to confirm', copy=False)
    state = fields.Selection([
        ('blocked', 'Unavailable'), ('ready', 'Ready'), ('running', 'Loading'), ('done', 'Complete'),
    ], compute='_compute_status')
    message = fields.Text(compute='_compute_status')

    @api.model
    def _check_admin(self):
        if not self.env.is_system():
            raise AccessError(_('Only Settings administrators can load demo market data.'))

    @api.model
    def _status(self):
        self._check_admin()
        if not load.is_sandbox(self.env):
            return 'blocked', _('This database is not designated for training. Use a demo or neutralized database. '
                                'For another dedicated sandbox, set enterprise_pulse.demo_database to its exact '
                                'database name in System Parameters.')
        job = self.env.ref(JOB)
        interrupted = job.stage in STEPS
        if interrupted and (job.write_date > fields.Datetime.now() - timedelta(minutes=1)
                            or not _try_lock(self.env.cr)):
            label = dict(job._fields['stage']._description_selection(self.env))[job.stage]
            return 'running', _('%s · %s. You can close this window and check progress later.',
                                job.company_id.name, label)
        try:
            load.validate_target(self.env)
            progress = load.check_existing(self.env(su=True))
        except ValueError as exc:
            return 'blocked', str(exc)
        if progress == 'done':
            return 'done', _('El Midan Hypermarket is already loaded. Select HM1 and Last 3 years on the dashboard.')
        if job.stage == 'done':
            return 'blocked', _('This import was completed previously. Check the existing HM1 data before retrying.')
        if job.stage == 'failed':
            return 'ready', _('Last attempt stopped. %s Retry to resume from the last completed step.', job.error)
        if interrupted or progress != 'catalog':
            return 'ready', _('A partial import was found. The next run will skip completed steps.')
        return 'ready', _('Ready to load El Midan Hypermarket into the current company.')

    @api.depends_context('company', 'uid')
    @api.depends('company_id')
    def _compute_status(self):
        state, message = self._status()
        for wizard in self:
            wizard.database = self.env.cr.dbname
            wizard.state = state
            wizard.message = message

    def action_refresh(self):
        self._check_admin()
        return self.env['ir.actions.actions']._for_xml_id(ACTION)

    def action_load(self):
        self.ensure_one()
        self._check_admin()
        if self.company_id != self.env.company or self.confirmation != self.env.cr.dbname:
            raise UserError(_('Check the active company and type the exact name of this database.'))
        if not _try_lock(self.env.cr):
            raise UserError(_('The market data import is already running.'))
        state, message = self._status()
        if state != 'ready':
            raise UserError(message)
        self.env.ref(JOB).sudo().write({
            'stage': 'catalog', 'company_id': self.env.company.id, 'requested_by': self.env.uid, 'error': False,
        })
        self.env.cr.postcommit.add(partial(_launch, self.env.cr.dbname, self.env.uid, self.env.company.id))
        return self.action_refresh()
