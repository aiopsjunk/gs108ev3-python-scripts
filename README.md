# NETGEAR GS108Ev3 Python ポート制御スクリプト

NETGEAR GS108Ev3 (8ポート ギガビット Plus Switch) のポートを
Python3スクリプトから制御するためのツールセットです。

## 前提条件

- **ファームウェア V2.06.03 以上が必須**（V2.06.24で動作確認済み）
- 旧FW（V2.00.xx系）ではWeb UIにポート制御機能がないため動作しません
- FWダウンロード: https://kb.netgear.com/000065636/GS108Ev3-Firmware-Version-2-06-24

## 実現方法

GS108Ev3は SNMP・CLI・REST API のいずれも非対応の「Plus Switch」です。
**Web GUI（HTTP）をスクレイピングする方式**でポートを制御します。

認証フローは [ElectricLab/netgear_admin](https://github.com/ElectricLab/netgear_admin) の実装を参考にしています。

```
1. GET /          → ログインページから rand 値を取得
2. パスワードと rand をインターリーブして MD5 ハッシュ化
3. POST /login.cgi → セッションCookie (GS108SID) を取得
4. GET /status.htm → hash 値 (CSRFトークン) + ポート状態を取得
5. POST /status.cgi → ポート設定変更
6. GET /logout.cgi → セッション解放
```

## ファイル構成

```
gs108ev3_common.py       # 共通ライブラリ（認証・パース・制御）
gs108ev3_port_enable.py  # ① ポート有効化スクリプト
gs108ev3_port_disable.py # ② ポート無効化スクリプト
gs108ev3_port_status.py  # ③ ポート状態確認スクリプト
```

## 必要環境

- Python 3.6以上
- **外部ライブラリ不要**（標準ライブラリのみ: `urllib`, `http.cookiejar`, `hashlib`, `re`, `json`）
- Debian 13 / Python 3.13.5 で動作確認済み

## 使い方

### ① ポート有効化

```bash
python3 gs108ev3_port_enable.py <スイッチIP> <パスワード> <ポート番号>

# 例: ポート1を有効化
python3 gs108ev3_port_enable.py 192.168.50.254 password 1
```

### ② ポート無効化

```bash
python3 gs108ev3_port_disable.py <スイッチIP> <パスワード> <ポート番号>

# 例: ポート1を無効化（確認プロンプトあり）
python3 gs108ev3_port_disable.py 192.168.50.254 password 1

# 確認なしで無効化
python3 gs108ev3_port_disable.py 192.168.50.254 password 1 --force
```

### ③ ポート状態確認

```bash
# 全ポートの状態
python3 gs108ev3_port_status.py 192.168.50.254 password --all

# 特定ポートの状態
python3 gs108ev3_port_status.py 192.168.50.254 password 8

# JSON形式で出力
python3 gs108ev3_port_status.py 192.168.50.254 password --all --json
```

### 出力例

```
============================================================
 GS108Ev3 ポート状態 (192.168.50.254)
============================================================
    Port  有効    リンク      速度設定         リンク速度
    ----  ----  ------   --------     --------
 🟢⬇ 1     有効    DOWN     自動(Auto)     -
 🟢⬇ 2     有効    DOWN     自動(Auto)     -
 🔴⬇ 3     無効    DOWN     無効(Disable)  -
 🟢⬇ 4     有効    DOWN     自動(Auto)     -
 🟢⬇ 5     有効    DOWN     自動(Auto)     -
 🟢⬇ 6     有効    DOWN     自動(Auto)     -
 🟢⬇ 7     有効    DOWN     自動(Auto)     -
 🟢⬆ 8     有効    UP       自動(Auto)     1000M
============================================================
凡例: 🟢有効 🔴無効  ⬆リンクUP ⬇リンクDOWN
```

### 共通オプション

| オプション | 説明 |
|-----------|------|
| `--debug` | デバッグ出力を有効にする |
| `--timeout N` | 通信タイムアウト秒数（デフォルト: 10） |
| `--sleep N` | リクエスト間隔秒数（デフォルト: 2） |

## ⚠️ 注意事項

1. **HTTPのみ（暗号化なし）**: パスワードはMD5ハッシュ化されますが、
   通信自体は平文です。信頼できるネットワーク内でのみ使用してください。

2. **管理ポートの無効化に注意**: スイッチへの管理接続に使用中のポートを
   無効化するとアクセスできなくなります。その場合は物理的な
   ファクトリーリセットボタンで復旧してください。

3. **同時接続制限**: Web UIは同時セッション数に制限があります。
   ブラウザでログイン中にスクリプトを実行するとエラーになる場合があります。
   「ログイン試行回数の上限」エラーが出た場合は数分待ってください。

4. **日本語/英語/ドイツ語FW対応**: ポート状態の文字列（「アップ」/「ダウン」/
   "Up"/"Down"）はいずれも正しくパースされます。

5. **SPEED設定値**:

   | 値 | 意味 |
   |----|------|
   | 1 | 自動(Auto) ← 有効化で使用 |
   | 2 | 無効(Disable) ← 無効化で使用 |
   | 3 | 10M Half Duplex |
   | 4 | 10M Full Duplex |
   | 5 | 100M Half Duplex |
   | 6 | 100M Full Duplex |

## 動作確認環境

- NETGEAR GS108Ev3 ファームウェア V2.06.24 (日本語版)
- Debian 13 (Linux 6.12.63) / Python 3.13.5

## 参考

- https://github.com/ElectricLab/netgear_admin
- https://github.com/foxey/py-netgear-plus
- https://github.com/Arkoxs/Netgear-SwitchAdmin

## ご利用にあたって

本スクリプトは自宅のテスト環境にて、プログラミング経験のない
おじさんが、AI（Claude Opus 4.6）にお願いしたらどんなことができるかを検証した
ものです。ご利用は自己責任でお願いします。
ライセンスの詳細は [LICENSE](LICENSE) をご確認ください。
