"""首次授权，仅为在册钉钉账号开通统筹管理，不变更驾驶舱角色。"""
import argparse
from api.routes_center import roster
from data.coordination import rows, save_batch

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('user_id')
    parser.add_argument('--commit', action='store_true')
    args = parser.parse_args()
    if any(row.get('manager') for row in rows('access')):
        parser.error('已有统筹管理员，请使用中心授权')
    person = next((p for p in roster() if p['id'] == args.user_id), None)
    if not person:
        parser.error('未匹配花名册')
    print(person['name'], person['departments'])
    if args.commit:
        save_batch('center-init', {'manager': True}, [dict(book='access', id=args.user_id,
                   version=0, patch={'manager': True, 'userId': args.user_id})])
