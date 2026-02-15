#!/usr/bin/env python3
"""
gs108ev3_port_status.py - NETGEAR GS108Ev3 ポート状態確認スクリプト

使用例:
    python3 gs108ev3_port_status.py 192.168.50.254 password 3
    python3 gs108ev3_port_status.py 192.168.50.254 password --all
    python3 gs108ev3_port_status.py 192.168.50.254 password --all --json
"""

import argparse
import json
import sys

from gs108ev3_common import GS108Ev3Controller, GS108Ev3Error


def main():
    parser = argparse.ArgumentParser(description="NETGEAR GS108Ev3 ポート状態確認")
    parser.add_argument("host", help="スイッチのIPアドレス")
    parser.add_argument("password", help="Web UIのパスワード")
    parser.add_argument("port", type=int, nargs="?", default=None, help="ポート番号 (1-8)")
    parser.add_argument("--all", action="store_true", help="全ポートの状態を表示")
    parser.add_argument("--json", action="store_true", dest="use_json", help="JSON形式で出力")
    parser.add_argument("--debug", action="store_true", help="デバッグ出力")
    parser.add_argument("--timeout", type=int, default=10, help="タイムアウト秒数 (デフォルト: 10)")
    parser.add_argument("--sleep", type=float, default=2, help="リクエスト間隔秒数 (デフォルト: 2)")
    args = parser.parse_args()

    show_all = args.all or args.port is None

    if not show_all and (args.port < 1 or args.port > 8):
        print("エラー: ポート番号は1〜8の範囲で指定してください。", file=sys.stderr)
        sys.exit(1)

    ctrl = GS108Ev3Controller(
        host=args.host, password=args.password,
        timeout=args.timeout, sleep_between_calls=args.sleep, debug=args.debug,
    )
    try:
        if not args.use_json:
            print(f"スイッチ {args.host} に接続中...")
        ctrl.login()
        if not args.use_json:
            print("ログイン成功\n")

        ports = ctrl.get_port_status()

        if show_all:
            if args.use_json:
                result = []
                for p in ports:
                    result.append({
                        "port": p.port_num,
                        "enabled": p.is_enabled,
                        "status": p.status,
                        "link_up": p.is_link_up,
                        "speed_setting": p.speed_description,
                        "linked_speed": p.linked_speed,
                        "flow_control": p.flow_control,
                        "max_mtu": p.max_mtu,
                    })
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(f"{'='*60}")
                print(f" GS108Ev3 ポート状態 ({args.host})")
                print(f"{'='*60}")
                print(f" {'':2} {'Port':<5} {'有効':<5} {'リンク':<8} {'速度設定':<12} {'リンク速度':<10}")
                print(f" {'':2} {'----':<5} {'----':<5} {'------':<8} {'--------':<12} {'--------':<10}")
                for p in ports:
                    en_icon = "🟢" if p.is_enabled else "🔴"
                    lk_icon = "⬆" if p.is_link_up else "⬇"
                    print(f" {en_icon}{lk_icon} {p.port_num:<5} {'有効' if p.is_enabled else '無効':<5} {'UP' if p.is_link_up else 'DOWN':<8} {p.speed_description:<12} {p.linked_speed:<10}")
                print(f"{'='*60}")
                print("凡例: 🟢有効 🔴無効  ⬆リンクUP ⬇リンクDOWN")
        else:
            target = None
            for p in ports:
                if p.port_num == args.port:
                    target = p
                    break
            if target is None:
                print(f"エラー: ポート {args.port} の情報が見つかりません。", file=sys.stderr)
                sys.exit(1)
            if args.use_json:
                print(json.dumps({
                    "port": target.port_num,
                    "enabled": target.is_enabled,
                    "status": target.status,
                    "link_up": target.is_link_up,
                    "speed_setting": target.speed_description,
                    "linked_speed": target.linked_speed,
                    "flow_control": target.flow_control,
                    "max_mtu": target.max_mtu,
                }, ensure_ascii=False, indent=2))
            else:
                en_icon = "🟢" if target.is_enabled else "🔴"
                lk_icon = "⬆" if target.is_link_up else "⬇"
                print(f"{en_icon}{lk_icon} ポート {target.port_num}: "
                      f"{'有効' if target.is_enabled else '無効'}, "
                      f"{'リンクUP' if target.is_link_up else 'リンクDOWN'}, "
                      f"速度設定={target.speed_description}, "
                      f"リンク速度={target.linked_speed}")

    except GS108Ev3Error as e:
        print(f"エラー: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        ctrl.logout()


if __name__ == "__main__":
    main()

