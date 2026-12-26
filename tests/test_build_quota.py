import unittest
from unittest import mock

from server import deploy


class BuildQuotaTests(unittest.TestCase):
    def test_builds_use_half_of_the_cores_and_at_least_one(self):
        self.assertEqual([deploy.build_quota(n) for n in (1, 2, 4, 6, 16)], [100, 100, 200, 300, 800])

    def test_the_limit_reaches_the_build_and_the_command_stays_whole(self):
        with mock.patch.dict(deploy._scope, ok=True), mock.patch.object(deploy.os, 'cpu_count', return_value=6):
            args = deploy.unthrottled(['npm', 'ci'])
        self.assertIn('CPUQuota=300%', args)
        self.assertEqual(args[args.index('--') + 1:], ['npm', 'ci'])

    def test_without_systemd_the_command_runs_as_it_is(self):
        with mock.patch.dict(deploy._scope, ok=False):
            self.assertEqual(deploy.unthrottled(['npm', 'ci']), ['npm', 'ci'])


if __name__ == '__main__':
    unittest.main()
