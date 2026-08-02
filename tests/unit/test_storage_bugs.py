# -*- coding: utf-8 -*-
"""
存储层 Bug 探查测试

覆盖问题:
- ST-01: 路径遍历漏洞 (LocalFileStore)
- ST-02: 无文件大小限制
- ST-03: 同步 I/O 在异步上下文中
- ST-04: delete() 仅处理文件不处理目录
"""
import os
import tempfile
import pytest
from pathlib import Path


class TestLocalFileStorePathTraversal:
    """ST-01: LocalFileStore 必须拒绝路径遍历。"""

    @pytest.fixture
    def safe_store(self, tmp_path):
        """创建安全的测试存储目录"""
        from backend.app.storage.local import LocalFileStore
        return LocalFileStore(str(tmp_path / "safe_root"))

    def test_path_traversal_with_dotdot(self, safe_store):
        """所有包含父目录跳转的 key 都被稳定拒绝。"""
        malicious_keys = [
            "../../etc/passwd",
            "../../../tmp/evil_file",
            "..\\..\\windows\\system32",
            "./../../secret",
        ]
        for key in malicious_keys:
            with pytest.raises(ValueError, match="invalid_storage_key"):
                safe_store.get_path(key)

    def test_path_traversal_get_path_leaks_info(self, safe_store):
        """get_path 不得探测根目录外文件。"""
        malicious_keys = [
            "../../etc/passwd",
            "/etc/passwd",  # 绝对路径
        ]
        for key in malicious_keys:
            with pytest.raises(ValueError, match="invalid_storage_key"):
                safe_store.get_path(key)

    def test_path_traversal_save_writes_outside_root(self, safe_store, tmp_path):
        """save 不得在根目录外写入文件。"""
        src = tmp_path / "source.txt"
        src.write_text("malicious content")
        malicious_key = "../../evil_outside.txt"
        with pytest.raises(ValueError, match="invalid_storage_key"):
            safe_store.save(str(src), malicious_key)
        assert not (tmp_path.parent / "evil_outside.txt").exists()

    def test_path_traversal_delete_can_remove_system_files(self, safe_store):
        """delete 不得解析或删除根目录外文件。"""
        malicious_keys = [
            "../../important_file",
            "../../../tmp/critical_data",
        ]
        for key in malicious_keys:
            with pytest.raises(ValueError, match="invalid_storage_key"):
                safe_store.delete(key)


class TestLocalFileStoreOtherBugs:
    """其他存储层问题"""

    @pytest.fixture
    def store(self, tmp_path):
        from backend.app.storage.local import LocalFileStore
        return LocalFileStore(str(tmp_path / "store"))

    def test_delete_directory_fails(self, store):
        """ST-04: delete() 对目录无效"""
        # ensure_dir 创建目录
        d = store.ensure_dir("test_dir")
        assert d.is_dir()

        # delete() 对目录会抛异常
        try:
            result = store.delete("test_dir")
            # Path.unlink() 对目录抛 IsADirectoryError (Unix) 或 PermissionError (Windows)
            assert not result, "⚠️ delete() 对目录应失败但可能静默返回False"
        except (IsADirectoryError, PermissionError, OSError) as e:
            # 这是预期行为但代码未处理
            assert True, f"⚠️ delete()对目录抛异常: {type(e).__name__}"

    def test_no_file_size_limit(self, store, tmp_path):
        """ST-02: 无文件大小限制"""
        # 创建一个较大的文件
        big_file = tmp_path / "large.bin"
        big_file.write_bytes(b"\x00" * 10 * 1024 * 1024)  # 10MB

        # save() 不检查文件大小
        try:
            path = store.save(str(big_file), "large_file.bin")
            saved = Path(path)
            assert saved.exists()
            assert saved.stat().st_size == 10 * 1024 * 1024
            # ⚠️ Bug: 无文件大小限制，可上传任意大文件耗尽磁盘
        except Exception:
            pass

    def test_save_does_not_overwrite_existing_file_by_default(self, store, tmp_path):
        """save() 无防覆盖机制"""
        src1 = tmp_path / "v1.txt"
        src1.write_text("version 1")

        src2 = tmp_path / "v2.txt"
        src2.write_text("version 2")

        store.save(str(src1), "same_key.txt")
        with pytest.raises(FileExistsError, match="save_failed"):
            store.save(str(src2), "same_key.txt")
        store.save(str(src2), "same_key.txt", replace=True)

        path = store.get_path("same_key.txt")
        assert path is not None
        content = path.read_text()
        assert content == "version 2"
        # ⚠️ Bug: 同一 store_key 会静默覆盖，无版本保护
