import unittest
from unittest import mock

import server_manager


class PublicIpSyncTests(unittest.TestCase):
    def test_sync_updates_stored_ip_and_returns_warning(self) -> None:
        with mock.patch.object(server_manager, "read_stored_ip", return_value="1.2.3.4"):
            with mock.patch.object(server_manager, "find_current_pub_id", return_value="5.6.7.8"):
                with mock.patch.object(server_manager, "store_ip") as store_ip:
                    result = server_manager.sync_public_ip()

        self.assertEqual(result.current_ip, "5.6.7.8")
        self.assertEqual(result.previous_ip, "1.2.3.4")
        self.assertTrue(result.changed)
        self.assertEqual(
            result.warning,
            "Warning: stored public ip changed and has been updated.",
        )
        store_ip.assert_called_once_with(server_manager.OLDPUBID, "5.6.7.8")

    def test_sync_initializes_missing_storage_without_warning(self) -> None:
        with mock.patch.object(server_manager, "read_stored_ip", return_value=None):
            with mock.patch.object(server_manager, "find_current_pub_id", return_value="5.6.7.8"):
                with mock.patch.object(server_manager, "store_ip") as store_ip:
                    result = server_manager.sync_public_ip()

        self.assertEqual(result.current_ip, "5.6.7.8")
        self.assertIsNone(result.previous_ip)
        self.assertFalse(result.changed)
        self.assertIsNone(result.warning)
        store_ip.assert_called_once_with(server_manager.OLDPUBID, "5.6.7.8")

    def test_private_ip_change_is_tracked(self) -> None:
        with mock.patch.object(server_manager, "read_stored_ip", return_value="192.168.0.2"):
            with mock.patch.object(server_manager, "find_current_private_ip", return_value="192.168.0.50"):
                with mock.patch.object(server_manager, "store_ip") as store_ip:
                    result = server_manager.sync_private_ip()

        self.assertEqual(result.current_ip, "192.168.0.50")
        self.assertEqual(result.previous_ip, "192.168.0.2")
        self.assertTrue(result.changed)
        self.assertEqual(result.warning, "Warning: stored private ip changed and has been updated.")
        store_ip.assert_called_once_with(server_manager.OLDPRIVID, "192.168.0.50")


class StartServerTests(unittest.TestCase):
    def test_start_server_continues_after_ip_change_warning(self) -> None:
        fake_proc = mock.Mock()
        fake_proc.pid = 4242
        fake_proc.poll.return_value = None

        fake_log_context = mock.MagicMock()
        fake_log_context.__enter__.return_value = mock.Mock()
        fake_log_file = mock.Mock()
        fake_log_file.parent = mock.Mock()
        fake_log_file.open.return_value = fake_log_context
        fake_jar_path = mock.Mock()
        fake_jar_path.exists.return_value = True
        messages: list[tuple[str, bool]] = []
        fake_stdout = ["[10:00:00] [Server thread/INFO]: Starting minecraft server version 1.20.1\n"]

        with mock.patch.object(server_manager, "server_status", return_value=(False, "not running")):
            with mock.patch.object(
                server_manager,
                "sync_public_ip",
                return_value=server_manager.IpSyncResult(
                    "Public IP", "5.6.7.8", "1.2.3.4", True, "Warning: stored public ip changed and has been updated."
                ),
            ):
                with mock.patch.object(
                    server_manager,
                    "sync_private_ip",
                    return_value=server_manager.IpSyncResult(
                        "Private IP", "192.168.0.50", "192.168.0.2", True, "Warning: stored private ip changed and has been updated."
                    ),
                ):
                    with mock.patch.object(server_manager, "write_pid") as write_pid:
                        with mock.patch.object(server_manager.subprocess, "Popen", return_value=fake_proc):
                            with mock.patch.object(server_manager, "is_port_open", return_value=True):
                                with mock.patch.object(server_manager, "LOG_FILE", fake_log_file):
                                    with mock.patch.object(server_manager, "relay_process_output") as relay_output:
                                        with mock.patch.object(server_manager, "BASE_DIR", mock.Mock(__truediv__=mock.Mock(return_value=fake_jar_path))):
                                            fake_proc.stdout = fake_stdout
                                            result = server_manager.start_server_with_result(
                                                "4G",
                                                "10G",
                                                "java",
                                                log=lambda message, use_stderr: messages.append((message, use_stderr)),
                                            )

        self.assertEqual(result.code, 0)
        self.assertEqual(
            result.warnings,
            [
                "Warning: stored public ip changed and has been updated.",
                "Warning: stored private ip changed and has been updated.",
            ],
        )
        self.assertIn("Server is listening on port", result.message)
        self.assertEqual(
            messages,
            [
                ("Public IP changed from '1.2.3.4' to '5.6.7.8'.", False),
                ("Private IP changed from '192.168.0.2' to '192.168.0.50'.", False),
                ("Warning: stored public ip changed and has been updated.", True),
                ("Warning: stored private ip changed and has been updated.", True),
                (f"Started server PID 4242; logging to {fake_log_file}", False),
                ("Launch command: java -Xms4G -Xmx10G -jar fabric-server-mc.1.20.1-loader.0.18.4-launcher.1.1.1.jar nogui", False),
                (f"Server is listening on port {server_manager.SERVER_PORT}.", False),
            ],
        )
        write_pid.assert_called_once_with(4242)
        relay_output.assert_called_once_with(fake_proc, fake_log_file)


if __name__ == "__main__":
    unittest.main()
