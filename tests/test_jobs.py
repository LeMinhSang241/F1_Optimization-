import threading
import unittest

from backend.jobs import JobManager


class TestJobs(unittest.TestCase):
    def test_progress_result_and_cancel_are_visible(self):
        manager = JobManager(max_jobs=1)
        started = threading.Event()
        finished = threading.Event()

        def work(progress, cancelled):
            progress({"step": 1})
            started.set()
            while not cancelled():
                finished.wait(.01)
            return {"stopped": True}

        job = manager.submit("test", work)
        self.assertTrue(started.wait(3))
        self.assertEqual(manager.status(job)["progress"], {"step": 1})
        manager.cancel(job)
        manager.shutdown()
        self.assertEqual(manager.status(job)["status"], "cancelled")
        self.assertEqual(manager.status(job)["result"], {"stopped": True})
        self.assertNotIn("result", manager.list()[0])

    def test_failed_result_is_not_published_as_completed_job(self):
        manager = JobManager()
        job = manager.submit("test", lambda *_: {"status": "failed", "error": "source changed"})
        manager._executor.shutdown(wait=True)
        self.assertEqual(manager.status(job)["status"], "failed")
        self.assertEqual(manager.status(job)["error"], "source changed")
        manager.shutdown()

    def test_unknown_job_and_closed_queue(self):
        manager = JobManager()
        with self.assertRaises(KeyError):
            manager.status("missing")
        manager.shutdown()
        with self.assertRaises(ValueError):
            manager.submit("test", lambda *_: {})


if __name__ == "__main__":
    unittest.main()
