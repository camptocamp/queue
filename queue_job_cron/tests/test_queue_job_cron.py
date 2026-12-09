# Copyright 2019 ACSONE SA/NV (<http://acsone.eu>)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tools import mute_logger

from odoo.addons.base.tests.common import BaseCommon


class TestQueueJobCron(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cron = cls.env["ir.cron"].create(
            {
                "name": "Queue job cron test",
                "model_id": cls.env.ref("base.model_res_partner").id,
                "state": "code",
                "code": "model.name_create('Queue cron test partner')",
                "interval_number": 1,
                "interval_type": "days",
            }
        )

    def test_queue_job_cron(self):
        cron = self.cron
        self.assertFalse(cron.run_as_queue_job)
        with self.enter_registry_test_mode():
            self.assertTrue(cron.method_direct_trigger())
        self.assertFalse(self.env["queue.job"].search([("name", "=", cron.name)]))

        cron.run_as_queue_job = True
        with self.enter_registry_test_mode():
            self.assertTrue(cron.method_direct_trigger())
        job = self.env["queue.job"].search([("name", "=", cron.name)])
        self.assertEqual(len(job), 1)
        self.assertEqual(job.name, cron.name)
        self.assertEqual(job.priority, cron.priority)
        self.assertEqual(job.user_id, cron.user_id)
        self.assertEqual(job.channel, cron.channel_id.complete_name)

    def test_queue_job_cron_depends(self):
        self.assertFalse(self.cron.run_as_queue_job)
        self.cron.run_as_queue_job = True
        self.assertEqual(
            self.cron.channel_id,
            self.env.ref("queue_job_cron.channel_root_ir_cron"),
        )

    def test_queue_job_cron_run(self):
        count_before = self.env["res.partner"].search_count([])
        self.cron._run_job_as_queue_job(self.cron.ir_actions_server_id)
        self.assertEqual(self.env["res.partner"].search_count([]), count_before + 1)

    def test_queue_job_no_parallelism(self):
        cron = self.cron
        cron.run_as_queue_job = True
        cron._delay_run_job_as_queue_job(cron.ir_actions_server_id)
        cron._delay_run_job_as_queue_job(cron.ir_actions_server_id)
        self.assertEqual(
            self.env["queue.job"].search_count([("name", "=", cron.name)]), 1
        )
        cron.no_parallel_queue_job_run = False
        cron._delay_run_job_as_queue_job(cron.ir_actions_server_id)
        self.assertEqual(
            self.env["queue.job"].search_count([("name", "=", cron.name)]), 2
        )

    def test_queue_job_cron_callback(self):
        cron = self.cron
        count_before = self.env["res.partner"].search_count([])
        # The core callback commits: use a test-mode cursor so all fixture
        # changes remain inside this test's transaction and are rolled back.
        with self.enter_registry_test_mode(), self.registry.cursor() as cr:
            cron.with_env(self.env(cr=cr))._callback(
                cron.name, cron.ir_actions_server_id.id
            )
        self.assertEqual(self.env["res.partner"].search_count([]), count_before + 1)

        cron.run_as_queue_job = True
        jobs_before = self.env["queue.job"].search_count([])
        with self.enter_registry_test_mode(), self.registry.cursor() as cr:
            cron.with_env(self.env(cr=cr))._callback(
                cron.name, cron.ir_actions_server_id.id
            )
        self.assertEqual(self.env["res.partner"].search_count([]), count_before + 1)
        self.assertEqual(self.env["queue.job"].search_count([]), jobs_before + 1)

    def test_manual_trigger_preserves_error_action(self):
        self.cron.code = "raise UserError('Queue cron test error')"
        with (
            self.enter_registry_test_mode(),
            mute_logger("odoo.addons.base.models.ir_cron"),
            self.registry.cursor() as cr,
        ):
            action = self.cron.with_env(self.env(cr=cr)).method_direct_trigger()
        self.assertEqual(action["type"], "ir.actions.client")
        self.assertEqual(action["tag"], "display_exception")
