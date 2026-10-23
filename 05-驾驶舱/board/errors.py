# -*- coding: utf-8 -*-
"""跨模块共享的受控错误类型。"""
from __future__ import annotations


class AuthError(RuntimeError):
    """A safe, classified authentication/authorization failure."""

    def __init__(self, code: str, message: str = "驾驶舱登录失败。"):
        super().__init__(message)
        self.code = code


class FinanceInputError(ValueError):
    """可以向用户说明的财务期间或受保护字段冲突。"""
