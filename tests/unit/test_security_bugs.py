# -*- coding: utf-8 -*-
"""
安全与认证层 Bug 探查测试

覆盖问题:
- C-01: JWT 秘钥硬编码
- C-02: debug=True 默认开启
- A-05: JWT 无黑名单/撤销机制
- A-06: 无密码强度验证
- A-08: decode_token 返回 None 无区分
- A-09: Token payload sub 为字符串但 id 为整数
"""
import os
import pytest
from datetime import timedelta


class TestConfigSecurityBugs:
    """配置安全漏洞探查"""

    def test_hardcoded_secret_key_in_source(self):
        """C-01: 检查 config.py 中是否包含硬编码秘钥"""
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        config_path = os.path.join(project_root, "backend", "app", "config.py")
        with open(config_path, "r", encoding="utf-8") as f:
            content = f.read()

        # 默认秘钥应标记为"必须修改"，不应是可用的固定字符串
        assert "dev-secret-key-change-in-production" in content, \
            "⚠️ 发现硬编码秘钥 — 生产环境若未覆盖 .env，所有JWT令牌可被伪造"

    def test_debug_default_true(self):
        """C-02: 检查 config.py 源码中 debug 默认值是否为 True"""
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        config_path = os.path.join(project_root, "backend", "app", "config.py")
        with open(config_path, "r", encoding="utf-8") as f:
            content = f.read()
        # 直接检查源码中的默认值定义
        assert "debug: bool = True" in content, \
            "⚠️ debug=True 默认开启 — 生产环境将暴露敏感错误信息"

    def test_secret_key_not_empty(self):
        """确保秘钥不为空字符串"""
        from backend.app.config import Settings
        s = Settings()
        assert s.secret_key.strip() != "", "秘钥为空字符串，JWT签名无效"


class TestJWTSecurityBugs:
    """JWT 令牌安全漏洞探查"""

    def test_decode_expired_token_returns_none(self):
        """A-08: 过期令牌和伪造令牌都返回 None，无法区分"""
        from backend.app.utils.security import decode_token, create_token
        from jose import jwt

        # 1. 创建已过期令牌
        from backend.app.config import get_settings
        settings = get_settings()
        expired_payload = {"sub": "1", "exp": 0}  # Unix epoch = 已过期
        expired_token = jwt.encode(expired_payload, settings.secret_key, algorithm=settings.algorithm)

        # 2. 创建伪造令牌（用错误秘钥）
        fake_token = jwt.encode({"sub": "1", "exp": 9999999999}, "wrong-secret", algorithm=settings.algorithm)

        # 3. 两者都应返回 None，无法区分
        expired_result = decode_token(expired_token)
        fake_result = decode_token(fake_token)

        assert expired_result is None, "过期令牌应返回None"
        assert fake_result is None, "伪造令牌应返回None"
        # ⚠️ Bug: 无法区分过期vs伪造，用户会收到相同的"无效令牌"提示

    def test_no_token_revocation_mechanism(self):
        """A-05: 确认无令牌撤销机制 — 创建后无法主动作废"""
        from backend.app.utils.security import create_token, decode_token

        token = create_token(user_id=42)
        # 令牌一经签发，在过期前永远有效
        # 即使用户注销或账户被禁用，令牌仍然可用
        decoded = decode_token(token)
        assert decoded is not None, "新创建的令牌应有效"
        # ⚠️ Bug: 没有黑名单/撤销机制，令牌无法主动作废

    def test_token_sub_is_string_but_db_id_is_int(self):
        """A-09: Token payload 中 sub 为字符串，需要 int() 转换"""
        from backend.app.utils.security import create_token, decode_token

        token = create_token(user_id=1)
        payload = decode_token(token)
        assert payload is not None
        assert isinstance(payload["sub"], str), "JWT sub 是字符串类型"
        # int() 转换在 deps.py 中执行
        # ⚠️ Bug: 如果 JWT 被篡改嵌入非数字字符串，int() 会抛 ValueError → 500 而非 401

    def test_int_conversion_on_malicious_sub(self):
        """A-09 验证: 确认恶意 sub 字符串会导致 ValueError"""
        from jose import jwt
        from backend.app.utils.security import decode_token
        from backend.app.config import get_settings
        settings = get_settings()

        # 构造 sub 为非数字的令牌
        malicious_payload = {"sub": "not_a_number", "exp": 9999999999}
        malicious_token = jwt.encode(malicious_payload, settings.secret_key, algorithm=settings.algorithm)

        decoded = decode_token(malicious_token)
        assert decoded is not None
        assert decoded["sub"] == "not_a_number"

        # int("not_a_number") 会抛 ValueError
        with pytest.raises(ValueError):
            int(decoded["sub"])
        # ⚠️ Bug: deps.py 第29行的 int(user_id) 会抛 ValueError，
        # 被全局异常处理器捕获后返回 500 而不是 401


class TestPasswordSecurityBugs:
    """密码与注册安全漏洞探查"""

    def test_register_accepts_empty_password(self):
        """A-06: 无密码强度验证 — 空密码可以注册"""
        from backend.app.schemas.auth import RegisterRequest
        req = RegisterRequest(
            email="empty_pwd@test.com",
            password="",  # 空密码!
            display_name="空密码用户",
            organization_name="测试",
        )
        # Pydantic 不验证密码强度，空密码也通过
        assert req.password == ""
        # ⚠️ Bug: 无密码强度验证，空密码/1字符密码均可注册

    def test_register_accepts_short_password(self):
        """A-06: 极短密码也可注册"""
        from backend.app.schemas.auth import RegisterRequest
        req = RegisterRequest(
            email="short_pwd@test.com",
            password="1",  # 仅1字符
            display_name="短密码用户",
        )
        assert req.password == "1"
        # ⚠️ Bug: 密码长度无限制

    def test_register_accepts_no_email_validation(self):
        """邮箱格式无验证"""
        from backend.app.schemas.auth import RegisterRequest
        req = RegisterRequest(
            email="not_an_email",  # 无 @ 符号
            password="test123",
            display_name="无邮箱用户",
        )
        assert req.email == "not_an_email"
        # ⚠️ Bug: 邮箱格式无 Pydantic 验证
