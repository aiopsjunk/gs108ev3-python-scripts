#!/usr/bin/env python3
"""
gs108ev3_common.py - NETGEAR GS108Ev3 共通ライブラリ
====================================================

GS108Ev3のWeb UIを操作してポートを制御するための共通モジュール。

認証フロー (netgear_admin.py実装に基づく):
  1. GET /          → ログインページから rand 値を取得
  2. パスワードと rand をインターリーブして MD5 ハッシュ化
  3. POST /login.cgi → セッションCookie (GS108SID) を取得
  4. GET /status.htm → hash 値 (CSRFトークン) とポート状態を取得
  5. POST /status.cgi → ポート設定変更

参考実装:
  https://github.com/ElectricLab/netgear_admin/blob/master/netgear_admin.py

実機検証済みエンドポイント (GS108Ev3 FW V2.06.xx):
  - /            → ログインページ (rand値を含む)
  - /login.cgi   → ログイン (MD5パスワードをPOST)
  - /status.htm  → ポート状態ページ (hash値 + ポート状態テーブル)
  - /status.cgi  → ポート設定変更 (POST)
  - /logout.cgi  → ログアウト
"""

import hashlib
import re
import sys
import time
import urllib.parse
import urllib.request


class GS108Ev3Error(Exception):
    """GS108Ev3操作時のエラー"""
    pass


class GS108Ev3LoginError(GS108Ev3Error):
    """ログイン失敗エラー"""
    pass


class PortInfo:
    """ポート情報を格納するクラス"""

    # SPEED設定値のマッピング
    SPEED_MAP = {
        "1": "自動(Auto)",
        "2": "無効(Disable)",
        "3": "10M Half",
        "4": "10M Full",
        "5": "100M Half",
        "6": "100M Full",
    }

    def __init__(self, port_num, status="", linked_speed="",
                 speed_setting="", flow_control="", max_mtu=""):
        self.port_num = int(port_num)
        self.status = status              # "アップ"/"ダウン"/"Up"/"Down"
        self.linked_speed = linked_speed  # "1000M", "-" 等
        self.speed_setting = speed_setting  # "1"=自動, "2"=無効
        self.flow_control = flow_control  # "1"=有効, "2"=無効
        self.max_mtu = max_mtu

    @property
    def is_link_up(self):
        """リンクアップしているか"""
        s = self.status.strip().lower()
        return s in ("up", "アップ")

    @property
    def is_enabled(self):
        """ポートが有効か（speed_setting != "2"）"""
        return self.speed_setting != "2"

    @property
    def speed_description(self):
        return self.SPEED_MAP.get(self.speed_setting, f"不明({self.speed_setting})")

    def __repr__(self):
        link_str = "リンクアップ" if self.is_link_up else "リンクダウン"
        enabled_str = "有効" if self.is_enabled else "無効"
        return (
            f"Port {self.port_num}: "
            f"ポート={enabled_str}, "
            f"状態={link_str}, "
            f"速度設定={self.speed_description}, "
            f"リンク速度={self.linked_speed or 'N/A'}"
        )


class GS108Ev3Controller:
    """
    NETGEAR GS108Ev3 スイッチコントローラ

    Web UIをHTTPで操作してポートを制御する。
    """

    DEFAULT_SLEEP = 2

    def __init__(self, host, password, timeout=10, sleep_between_calls=None, debug=False):
        """
        Args:
            host: スイッチのIPアドレス (例: "192.168.50.254")
            password: Web UIのパスワード
            timeout: HTTP通信タイムアウト秒数
            sleep_between_calls: リクエスト間のスリープ秒数 (デフォルト: 2)
            debug: デバッグ出力を有効にする
        """
        self.host = host
        self.base_url = f"http://{host}"
        self.password = password
        self.timeout = timeout
        self.sleep = sleep_between_calls if sleep_between_calls is not None else self.DEFAULT_SLEEP
        self.debug = debug

        self._cookie_name = None
        self._cookie_val = None
        self._hash_val = None
        self._logged_in = False

    def _debug_print(self, msg):
        if self.debug:
            print(f"[DEBUG] {msg}", file=sys.stderr)

    def _http_get(self, path, use_cookie=True):
        """HTTP GETリクエスト"""
        url = f"{self.base_url}{path}"
        self._debug_print(f"GET {url}")
        req = urllib.request.Request(url, method="GET")
        req.add_header("User-Agent", "Mozilla/5.0")
        if use_cookie and self._cookie_name and self._cookie_val:
            req.add_header("Cookie", f"{self._cookie_name}={self._cookie_val}")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                headers = dict(resp.headers)
                self._debug_print(f"Response: {resp.status}, {len(body)} bytes")
                return resp.status, body, headers
        except Exception as e:
            raise GS108Ev3Error(f"通信エラー (GET {path}): {e}") from e

    def _http_post(self, path, data, use_cookie=True):
        """HTTP POSTリクエスト"""
        url = f"{self.base_url}{path}"
        self._debug_print(f"POST {url} data={list(data.keys())}")
        encoded = urllib.parse.urlencode(data).encode()
        req = urllib.request.Request(url, data=encoded, method="POST")
        req.add_header("User-Agent", "Mozilla/5.0")
        if use_cookie and self._cookie_name and self._cookie_val:
            req.add_header("Cookie", f"{self._cookie_name}={self._cookie_val}")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                headers = dict(resp.headers)
                self._debug_print(f"Response: {resp.status}, {len(body)} bytes")
                return resp.status, body, headers
        except Exception as e:
            raise GS108Ev3Error(f"通信エラー (POST {path}): {e}") from e

    def _wait(self):
        """リクエスト間のスリープ"""
        if self.sleep > 0:
            time.sleep(self.sleep)

    # =========================================================================
    # パスワード準備（FWバージョンにより平文 or MD5）
    # =========================================================================
    def _prepare_password(self):
        """
        ログインページを取得し、パスワードの送信形式を判定する。

        - rand値がある場合 (新FW V2.06.08+): パスワードとrandをインターリーブしてMD5化
        - rand値がない場合 (旧FW): パスワードを平文のまま送信

        Returns:
            str: 送信用パスワード文字列
        """
        _, body, _ = self._http_get("/", use_cookie=False)

        # rand値を探す
        rand_val = None
        for pat in [
            r"id=['\"]rand['\"].*?value=['\"](\d+)['\"]",
            r"name=['\"]rand['\"].*?value=['\"](\d+)['\"]",
            r"value=['\"](\d+)['\"].*?name=['\"]rand['\"]",
        ]:
            m = re.search(pat, body, re.IGNORECASE)
            if m:
                rand_val = m.group(1)
                break

        if rand_val:
            # 新FW: rand + パスワードをインターリーブしてMD5
            self._debug_print(f"rand値あり（新FW方式）: {rand_val}")
            merged = []
            i = 0
            for c in rand_val:
                if i < len(self.password):
                    merged.append(self.password[i])
                    i += 1
                merged.append(c)
            if i < len(self.password):
                merged.append(self.password[i:])
            pw = hashlib.md5("".join(merged).encode()).hexdigest()
            self._debug_print(f"MD5パスワード: {pw[:8]}...")
            return pw
        else:
            # 旧FW: 平文パスワード
            self._debug_print("rand値なし（旧FW方式）: 平文パスワードを使用")
            return self.password

    # =========================================================================
    # ログイン + hash取得
    # =========================================================================
    def login(self):
        """
        スイッチにログインしてセッションを確立する。

        1. GET / でログインページ取得、FW方式判定
        2. POST /login.cgi でCookie取得
        3. GET /status.htm で hash値取得
        """
        # Step 1: パスワード準備（FW自動判定）
        pw = self._prepare_password()
        self._wait()

        # Step 2: ログイン
        _, body, headers = self._http_post(
            "/login.cgi", {"password": pw}, use_cookie=False,
        )
        self._wait()

        # エラーチェック
        if "The password is invalid" in body:
            raise GS108Ev3LoginError("パスワードが正しくありません。")
        if "The maximum number of attempts has been reached" in body:
            raise GS108Ev3LoginError(
                "ログイン試行回数の上限に達しました。数分待ってから再試行してください。"
            )

        # Cookie取得
        set_cookie = headers.get("Set-Cookie") or headers.get("set-cookie") or ""
        self._debug_print(f"Set-Cookie: {set_cookie[:80]}...")
        cookie_match = re.search(r"([A-Za-z0-9_]+)=([^;]+);", set_cookie)
        if not cookie_match:
            raise GS108Ev3LoginError("ログインCookieを取得できませんでした。")
        self._cookie_name = cookie_match.group(1)
        self._cookie_val = cookie_match.group(2)
        self._debug_print(f"Cookie: {self._cookie_name}={self._cookie_val[:20]}...")

        # Step 4: status.htm から hash 値取得
        _, status_html, _ = self._http_get("/status.htm")
        self._wait()
        self._hash_val = self._extract_hash(status_html)
        self._debug_print(f"hash値: {self._hash_val}")

        self._logged_in = True
        return True

    def _extract_hash(self, html):
        """status.htm から hash 値 (CSRFトークン) を抽出"""
        patterns = [
            r"name=['\"]hash['\"][^>]*value=['\"]([^'\"]+)['\"]",
            r"value=['\"]([^'\"]+)['\"][^>]*name=['\"]hash['\"]",
            r"id=['\"]hash['\"][^>]*value=['\"]([^'\"]+)['\"]",
        ]
        for pat in patterns:
            m = re.search(pat, html, re.IGNORECASE)
            if m:
                return m.group(1)
        self._debug_print(f"status.htm先頭500文字:\n{html[:500]}")
        raise GS108Ev3Error("status.htm から hash 値を取得できませんでした。")

    # =========================================================================
    # ログアウト
    # =========================================================================
    def logout(self):
        """ログアウト（セッション解放）"""
        if self._logged_in:
            try:
                self._http_get("/logout.cgi")
            except GS108Ev3Error:
                pass
            finally:
                self._cookie_name = None
                self._cookie_val = None
                self._hash_val = None
                self._logged_in = False

    def _ensure_logged_in(self):
        if not self._logged_in:
            self.login()

    # =========================================================================
    # ポート状態取得
    # =========================================================================
    def get_port_status(self):
        """
        全ポートの状態を取得する。

        /status.htm の実機HTML構造 (V2.06.24 日本語FW):
            各ポート行は <tr class="portID"> で始まり、
            hidden input の value にデータが格納されている:
              <td>...<input type="hidden" value="ポート番号"></td>
              <td>...<input type="hidden" value="ステータス"></td>  ← "アップ"/"ダウン"/"Up"/"Down"
              <td>...<input type="hidden" value="速度設定値"></td>  ← "1"=自動, "2"=無効
              <td>...<input type="hidden" value="リンク速度"></td>  ← "1000M", "-"
              <td>...<input type="hidden" value="FC設定値"></td>
              <td>...<input type="hidden" value="MTU"></td>

        Returns:
            list[PortInfo]: ポート情報のリスト
        """
        self._ensure_logged_in()
        _, body, _ = self._http_get("/status.htm")

        ports = []

        # portID行を分割して各行を処理
        port_blocks = re.split(r'<tr\s+class="portID">', body, flags=re.IGNORECASE)

        for block in port_blocks[1:]:  # 最初の要素はヘッダー部分なのでスキップ
            # hidden input の value を順番に抽出
            hidden_values = re.findall(
                r'<input\s+type="hidden"\s+value="([^"]*)"',
                block,
                re.IGNORECASE,
            )
            # 期待: [ポート番号, ステータス, 速度設定, リンク速度, FC設定, MTU]
            if len(hidden_values) >= 4:
                port_num = int(hidden_values[0])
                status = hidden_values[1]       # "アップ"/"ダウン"/"Up"/"Down"
                speed_setting = hidden_values[2] # "1"=自動, "2"=無効, etc.
                linked_speed = hidden_values[3]  # "1000M", "-", etc.
                flow_control = hidden_values[4] if len(hidden_values) > 4 else ""
                max_mtu = hidden_values[5] if len(hidden_values) > 5 else ""

                ports.append(PortInfo(
                    port_num=port_num,
                    status=status,
                    linked_speed=linked_speed,
                    speed_setting=speed_setting,
                    flow_control=flow_control,
                    max_mtu=max_mtu,
                ))

        if not ports:
            self._debug_print(f"パース失敗。status.htm:\n{body[:500]}")
            raise GS108Ev3Error("ポート情報を取得できませんでした。")
        return ports

    def get_single_port_status(self, port_num):
        """特定ポートの状態を取得"""
        if port_num < 1 or port_num > 8:
            raise ValueError("ポート番号は1〜8の範囲で指定してください。")
        for port in self.get_port_status():
            if port.port_num == port_num:
                return port
        raise GS108Ev3Error(f"ポート{port_num}の情報が見つかりませんでした。")

    # =========================================================================
    # ポート設定変更
    # =========================================================================
    def _set_port(self, port_num, speed):
        """
        ポートの速度設定を変更する。

        POST /status.cgi:
          portN=checked, SPEED=1or2, FLOW_CONTROL=2, hash=xxxxx

        SPEED値:
          1 = Auto (有効化)
          2 = Disable (無効化)
        """
        if port_num < 1 or port_num > 8:
            raise ValueError("ポート番号は1〜8の範囲で指定してください。")

        self._ensure_logged_in()

        # hash値を最新化
        _, status_html, _ = self._http_get("/status.htm")
        self._hash_val = self._extract_hash(status_html)
        self._wait()

        data = {
            f"port{port_num}": "checked",
            "SPEED": speed,
            "FLOW_CONTROL": "2",
            "hash": self._hash_val,
        }
        _, body, _ = self._http_post("/status.cgi", data)

        if "The maximum number of attempts has been reached" in body:
            raise GS108Ev3Error("スイッチがレート制限中です。数分待ってから再試行してください。")
        self._wait()

    def enable_port(self, port_num):
        """ポートを有効化する (SPEED=1: Auto)"""
        self._set_port(port_num, speed="1")

    def disable_port(self, port_num):
        """ポートを無効化する (SPEED=2: Disable)"""
        self._set_port(port_num, speed="2")

