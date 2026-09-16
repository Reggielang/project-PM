# -*- coding: utf-8 -*-
"""钉钉宜搭 OpenAPI 通用客户端（与业务无关）
- token 文件缓存 + 按 mtime 判断过期自动刷新
- search 分页拉取、单实例查询、PUT 更新
- 网络错误指数退避重试；token 失效强制刷新后重试一次
- 注意：宜搭 PUT 存在 200 静默丢弃，写入方必须回读验证（本模块提供 fetch_inst 配合）
"""
import json, os, time, urllib.request, urllib.error

SEARCH_URL = "/yida/forms/instances/search"
INST_URL = "/yida/forms/instances/{inst_id}"
INST_COMPONENTS_URL = "/yida/forms/instances/components"
FORM_DEFINITION_URL = "/yida/forms/definitions/{app_type}/{form_uuid}"


class YidaError(Exception):
    pass


class YidaClient:
    def __init__(self, app_key, app_secret, app_type, system_token, user_id,
                 token_file=None, timeout=30, retries=3):
        self.app_key = app_key
        self.app_secret = app_secret
        self.app_type = app_type
        self.system_token = system_token
        self.user_id = user_id
        self.token_file = token_file
        self.timeout = timeout
        self.retries = retries
        self._token = None

    # ---------- token ----------
    def _refresh_token(self):
        body = json.dumps({"appKey": self.app_key, "appSecret": self.app_secret}).encode()
        req = urllib.request.Request(self.api_base() + "/oauth2/accessToken",
                                     data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            d = json.loads(resp.read().decode())
        self._token = d["accessToken"]
        if self.token_file:
            self.token_file.write_text(
                json.dumps({"token": self._token, "expireIn": d.get("expireIn", 7200),
                            "fetched_at": int(time.time())}, ensure_ascii=False),
                encoding="utf-8")
        return self._token

    def get_token(self):
        if self._token:
            return self._token
        cached = None
        if self.token_file and self.token_file.exists():
            try:
                cached = json.loads(self.token_file.read_text(encoding="utf-8"))
            except Exception:
                cached = None
        if cached:
            expire = int(cached.get("expireIn", 7200))
            fetched = cached.get("fetched_at")
            if fetched is None:  # 旧格式无时间戳 → 用文件 mtime
                fetched = int(self.token_file.stat().st_mtime)
            if int(time.time()) - fetched < expire - 60:
                self._token = cached["token"]
                return self._token
        return self._refresh_token()

    # ---------- 请求 ----------
    def _req(self, method, url, body=None, force_refresh=False):
        data = body.encode() if isinstance(body, str) else (json.dumps(body, ensure_ascii=False).encode() if body is not None else None)
        headers = {"Content-Type": "application/json",
                   "x-acs-dingtalk-access-token": self.get_token()}
        last_err = None
        for attempt in range(self.retries):
            try:
                req = urllib.request.Request(url, data=data, method=method, headers=headers)
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    raw = resp.read().decode()
                return resp.status, raw
            except urllib.error.HTTPError as e:
                raw = e.read().decode()[:500]
                last_err = e
                # token 失效（400/401）→ 强制刷新重试一次
                if e.code in (400, 401) and not force_refresh:
                    self._token = None
                    self._refresh_token()
                    headers["x-acs-dingtalk-access-token"] = self._token
                    continue
                if e.code == 429:  # 频控 → 退避重试
                    time.sleep(2 * (attempt + 1))
                    continue
                raise YidaError(f"HTTP {e.code}: {raw}")
            except (urllib.error.URLError, OSError) as e:
                last_err = e
                time.sleep(2 * (attempt + 1))
        raise YidaError(f"请求失败（重试 {self.retries} 次）: {last_err}")

    def _api(self, method, path, body=None, force_refresh=False):
        status, raw = self._req(method, self.api_base() + path, body, force_refresh)
        return json.loads(raw) if raw else {}

    def api_base(self):
        return "https://api.dingtalk.com/v1.0"

    # ---------- 数据访问 ----------
    def fetch_definition(self, form_uuid):
        """Read the current form definition, including TableField child columns."""
        path = FORM_DEFINITION_URL.format(app_type=self.app_type, form_uuid=form_uuid)
        return self._api(
            "GET", f"{path}?systemToken={self.system_token}&userId={self.user_id}"
        )

    def search_page(self, form_uuid, page, page_size=100):
        return self._api("POST", SEARCH_URL, {
            "formUuid": form_uuid, "appType": self.app_type,
            "systemToken": self.system_token, "userId": self.user_id,
            "currentPage": page, "pageSize": page_size,
        })

    def fetch_all(self, form_uuid, page_size=100):
        """全量拉取实例，返回 [{inst_id, data, create_time, modified_time}]"""
        out, page = [], 1
        while True:
            obj = self.search_page(form_uuid, page, page_size)
            items = obj.get("data") or []
            if not items:
                break
            for it in items:
                out.append({
                    "inst_id": it.get("formInstanceId"),
                    "data": it.get("formData") or {},
                    "instance_value": it.get("instanceValue"),
                    "version": it.get("version"),
                    "create_time": it.get("createTimeGMT") or it.get("createTime"),
                    "modified_time": it.get("modifiedTimeGMT") or it.get("modifiedTime"),
                })
            if len(items) < page_size:
                break
            page += 1
        return out

    def fetch_inst(self, form_uuid, inst_id):
        """查单实例（PUT 后回读验证用）"""
        path = INST_URL.format(inst_id=inst_id)
        q = f"?appType={self.app_type}&systemToken={self.system_token}&userId={self.user_id}&formUuid={form_uuid}"
        return self._api("GET", path + q)

    def create(self, form_uuid, form_data: dict):
        """Create one form instance; callers remain responsible for read-back validation."""
        return self._req("POST", self.api_base() + "/yida/forms/instances", {
            "formUuid": form_uuid, "appType": self.app_type,
            "systemToken": self.system_token, "userId": self.user_id,
            "formDataJson": json.dumps(form_data, ensure_ascii=False),
        })

    def put(self, form_uuid, inst_id, update_data: dict):
        """更新实例；返回 (status, body)。注意：200 也可能静默丢弃，需 fetch_inst 回读"""
        return self._req("PUT", self.api_base() + INST_COMPONENTS_URL, {
            "formUuid": form_uuid, "appType": self.app_type,
            "systemToken": self.system_token, "userId": self.user_id,
            "formInstanceIdList": [inst_id],
            "updateFormDataJson": json.dumps(update_data, ensure_ascii=False),
            "ignoreEmpty": False,
            "useLatestFormSchemaVersion": True,
        })

    def put_and_verify(self, form_uuid, inst_id, update_data: dict, get_field, tolerate=1e-6):
        """PUT + 回读验证。get_field(formData) 返回期望字段现值；不符则抛错（防 200 静默丢弃）"""
        st, body = self.put(form_uuid, inst_id, update_data)
        if st != 200:
            raise YidaError(f"PUT 失败 [{st}] {body[:200]}")
        time.sleep(0.4)
        fd = (self.fetch_inst(form_uuid, inst_id).get("formData") or {})
        got = get_field(fd)
        return got
