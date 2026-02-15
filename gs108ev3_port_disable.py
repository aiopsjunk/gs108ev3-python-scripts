#!/usr/bin/env python3
"""
gs108ev3_port_disable.py - NETGEAR GS108Ev3 ポート無効化スクリプト

使用例:
    python3 gs108ev3_port_disable.py 192.168.50.254 password 3
    python3 gs108ev3_port_disable.py 192.168.50.254 password 3 --force

⚠️ 管理用ポートを無効化するとスイッチにアクセスできなくなります！
"""

import argparse
import sys

from gs108ev3_common import GS108Ev3Controller, GS108Ev3Error


def main():
    parser = argparse.ArgumentParser(description="NETGEAR GS108Ev3 ポート無効化")
    parser.add_argument("host", help="スイッチのIPアドレス")
    parser.add_argument("password", help="Web UIのパスワード")
    parser.add_argument("port", type=int, help="ポート番号 (1-8)")
    parser.add_argument("--force", action="store_true", help="確認プロンプトをスキップ")
    parser.add_argument("--debug", action="store_true", help="デバッグ出力")
    parser.add_argument("--timeout", type=int, default=10, help="タイムアウト秒数 (デフォルト: 10)")
    parser.add_argument("--sleep", type=float, default=2, help="リクエスト間隔秒数 (デフォルト: 2)")
    args = parser.parse_args()

    if args.port < 1 or args.port > 8:
        print("エラー: ポート番号は1〜8の範囲で指定してください。", file=sys.stderr)
        sys.exit(1)

    if not args.force:
        print(f"⚠️  警告: ポート {args.port} を無効化します。")
        print(f"   管理用ポートの場合、スイッチにアクセスできなくなります！")
        answer = input("続行しますか？ (y/N): ").strip().lower()
        if answer != "y":
            print("キャンセルしました。")
            sys.exit(0)

    ctrl = GS108Ev3Controller(
        host=args.host, password=args.password,
        timeout=args.timeout, sleep_between_calls=args.sleep, debug=args.debug,
    )
    try:
        print(f"スイッチ {args.host} に接続中...")
        ctrl.login()
        print("ログイン成功")

        print(f"ポート {args.port} を無効化中...")
        ctrl.disable_port(args.port)
        print(f"✅ ポート {args.port} を無効化しました (SPEED=Disable)")

        try:
            port_info = ctrl.get_single_port_status(args.port)
            print(f"   現在の状態: {port_info}")
        except GS108Ev3Error:
            print("   （状態確認はスキップされました）")
    except GS108Ev3Error as e:
        print(f"エラー: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        ctrl.logout()


if __name__ == "__main__":
    main()

