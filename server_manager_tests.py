import unittest
from unittest import mock

import server_manager


class PublicIpSyncTests(unittest.TestCase):
    def test_sync_updates_stored_ip_and_returns_warning(self) -> None:
        with mock.patch.object(server_manager, "read_stored_pub_id", return_value="1.2.3.4"):
            with mock.patch.object(server_manager, "find_current_pub_id", return_value="5.6.7.8"):
                with mock.patch.object(server_manager, "store_pub_id") as store_pub_id:
                    current_ip, warnings = server_manager.sync_public_ip()

        self.assertEqual(current_ip, "5.6.7.8")
        self.assertEqual(
            warnings,
            ["Warning: stored public IP changed from '1.2.3.4' to '5.6.7.8' and has been updated."],
        )
        store_pub_id.assert_called_once_with("5.6.7.8")

    def test_sync_initializes_missing_storage_without_warning(self) -> None:
        with mock.patch.object(server_manager, "read_stored_pub_id", return_value=None):
            with mock.patch.object(server_manager, "find_current_pub_id", return_value="5.6.7.8"):
                with mock.patch.object(server_manager, "store_pub_id") as store_pub_id:
                    current_ip, warnings = server_manager.sync_public_ip()

        self.assertEqual(current_ip, "5.6.7.8")
        self.assertEqual(warnings, [])
        store_pub_id.assert_called_once_with("5.6.7.8")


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

        with mock.patch.object(server_manager, "server_status", return_value=(False, "not running")):
            with mock.patch.object(server_manager, "sync_public_ip", return_value=("5.6.7.8", ["Warning: stored public IP changed."])):
                with mock.patch.object(server_manager, "write_pid") as write_pid:
                    with mock.patch.object(server_manager.subprocess, "Popen", return_value=fake_proc):
                        with mock.patch.object(server_manager, "is_port_open", return_value=True):
                            with mock.patch.object(server_manager, "LOG_FILE", fake_log_file):
                                with mock.patch.object(server_manager, "BASE_DIR", mock.Mock(__truediv__=mock.Mock(return_value=fake_jar_path))):
                                    result = server_manager.start_server_with_result(
                                        "4G",
                                        "10G",
                                        "java",
                                        log=lambda message, use_stderr: messages.append((message, use_stderr)),
                                    )

        self.assertEqual(result.code, 0)
        self.assertEqual(result.current_public_ip, "5.6.7.8")
        self.assertEqual(result.warnings, ["Warning: stored public IP changed."])
        self.assertIn("Server is listening on port", result.message)
        self.assertEqual(
            messages,
            [
                ("Public IP: 5.6.7.8", False),
                ("Warning: stored public IP changed.", True),
                (f"Started server PID 4242; logging to {fake_log_file}", False),
                ("Launch command: java -Xms4G -Xmx10G -jar fabric-server-mc.1.20.1-loader.0.18.4-launcher.1.1.1.jar nogui", False),
                (f"Server is listening on port {server_manager.SERVER_PORT}.", False),
            ],
        )
        write_pid.assert_called_once_with(4242)


if __name__ == "__main__":
    unittest.main()
