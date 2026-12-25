from contextlib import nullcontext
from datetime import date, datetime, timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api import deps, routes_center
from api.main import app
from auth.session import Principal
from data import coordination as center
from scripts import push_center_weekly as push


def test_meeting_display_and_import(monkeypatch):
    from io import BytesIO
    from openpyxl import Workbook
    from data import center_import

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = '往期'
    sheet.append(['年份', '月份', '类别', '事项', '事项具体内容'])
    sheet.append([2025, '9月', 'PZ123', '项目申报', '复核'])
    sheet.append([None, None, 'ALL', '人员招聘', '招聘'])
    sheet.merge_cells('A2:A3')
    sheet.merge_cells('B2:B3')
    sheet.append([None, None, '', '质量提升', '另议'])
    current = workbook.create_sheet('当月')
    current.append(['版本号：20260509', '会议时间：2026-12-3'])
    current.append(['类别', '事项', '事项具体内容'])
    current.append(['智能体', 'ALL', '培训'])
    buf = BytesIO()
    workbook.save(buf)
    items = center_import.preview(buf.getvalue(), 'meetings', '研发月例会.xlsx')
    assert [(i['patch']['meetingDate'], i['patch']['category']) for i in items] == [
        ('2025-09', '项目申报'), ('2025-09', '人员招聘'), ('', '质量提升'), ('2026-12-03', '智能体')]
    assert items[1]['id'] == center.digest('研发月例会.xlsx / 往期|||招聘|')
    assert '年份' not in items[1]['patch']['original']
    assert center_import.meeting_category({'类别':'SU083', '事项':'SU083'}) == '项目相关'
    minutes = {'source':'生产月例会 · 2026-12-03 · 例会讨论'}
    center_import.meeting_display(minutes)
    assert minutes['meetingDate'] == '2026-12-03'
    # 老记录没有合并单元格的年月，责任人也可能只能看到该组中的一行。
    old = dict(id=items[1]['id'], owners=['u'], category='ALL', original=items[1]['patch']['original'])
    monkeypatch.setitem(center_import._LEGACY_DATES, old['id'], '2025-09')
    monkeypatch.setattr(routes_center, 'actor', lambda request: ('u', {'pages':['meetings']}))
    monkeypatch.setattr(center, 'rows', lambda book: [dict(old),dict(old,owners=['other'])])
    result, = routes_center.listing('meetings', None)
    assert (result['meetingDate'], result['category']) == ('2025-09', '人员招聘')
    old.update(category='招聘管理', meetingDate='2025-09-09')
    result, = routes_center.listing('meetings', None)
    assert (result['meetingDate'], result['category']) == ('2025-09-09', '招聘管理')


def test_center_scope(monkeypatch):
    monkeypatch.setattr(deps, 'principal_from_request', lambda req: Principal('own', '测试'))
    monkeypatch.setattr(deps, 'grant_for_principal', lambda principal: None)
    monkeypatch.setattr(center, 'rights', lambda uid: dict(pages=['meetings', 'daily']))
    monkeypatch.setattr(center, 'rows', lambda book: [] if book == 'administrators' else [dict(owners=[owner], history=['secret']) for owner in ('own','other')])
    client = TestClient(app)
    assert client.get('/api/center').json()['pages'] == ['meetings']
    assert client.get('/api/center/rows/meetings').json() == [{'owners':['own'], 'risk':''}]
    for path in ('/api/center/rows/daily','/api/center/rows/access','/api/center/rows/overview',
                 '/api/center/people','/api/bootstrap','/api/datasets'):
        assert client.get(path).status_code == 403


def test_portal_login_does_not_grant_board(monkeypatch):
    from errors import AuthError
    user = Principal('center-only', '测试')
    monkeypatch.setattr(deps.DingTalkSSOClient, 'exchange_auth_code', lambda self, code: user)
    monkeypatch.setattr(deps, 'grant_for_principal', lambda principal: None)
    monkeypatch.setattr(center.engine, 'mysql_configured', lambda: True)
    monkeypatch.setattr(center, 'rights', lambda uid: {'pages':['meetings']})
    with pytest.raises(AuthError):
        deps.authenticate_auth_code('test')
    assert deps.authenticate_auth_code('test', portal=True) == user
    monkeypatch.setattr(center, 'rights', lambda uid: {})
    with pytest.raises(AuthError):
        deps.authenticate_auth_code('test', portal=True)


def test_draft(monkeypatch):
    import json
    monkeypatch.setattr(routes_center, 'actor', lambda *args: ('manager', {}))
    reply = {'minutes':'LA114 专项会', 'items':[{'title':'联合复核','names':'甲、乙','question':'日期待核实'}]}
    calls = []
    def fake(messages):
        calls.append(messages)
        raw = json.dumps(reply)
        yield raw[:10]
        yield raw[10:]
    monkeypatch.setattr(routes_center.client, 'stream_chat', fake)
    assert routes_center.draft(routes_center.Notes(text='LA114 联合复核'), None) == reply
    assert calls[0][1] == {'role':'user', 'content':'LA114 联合复核'}
    assert '保留原意和执行细节' in calls[0][0]['content']
    reply['items'] = [None]
    with pytest.raises(HTTPException) as error:
        routes_center.draft(routes_center.Notes(text='模拟异常结构'), None)
    assert error.value.status_code == 502


def test_removed_tasks(monkeypatch):
    row = dict(id='x', owners=['u'], title='示例', due='2026-12-01', removed=True)
    monkeypatch.setattr(routes_center, 'actor', lambda *args: ('manager', {'manager':True}))
    monkeypatch.setattr(center, 'rows', lambda book: [row])
    assert routes_center.listing('meetings', None) == []
    assert routes_center.recycle('meetings', None) == [row]
    assert not center.risk(row, date(2026,12,14))
    with pytest.raises(HTTPException) as error:
        center.change('meetings', row, {'feedback':'反馈'}, 'u', {'pages':['meetings']})
    assert error.value.status_code == 403
    restored = center.change('meetings', row, {'removed':False}, 'manager', {'manager':True})
    assert center.risk(restored, date(2026,12,14))



def test_projects(monkeypatch):
    data = dict(projects=[dict(code='A', totB=200),dict(code='B')], tasks=[dict(code='A',work='测试')])
    monkeypatch.setattr(routes_center, 'build_merged_board_data', lambda *args: data)
    grant = dict(limited=True, codes=['A'])
    result = routes_center.projects('progress', grant)
    assert len(result) == 1 and 'totB' not in result[0] and result[0]['tasks'][0]['work'] == '测试'
    data['tasks'][0]['work'] = '已更新'
    assert routes_center.projects('progress', grant)[0]['tasks'][0]['work'] == '已更新'


def test_engineering_permissions_and_import(monkeypatch):
    from data.construction import records
    from openpyxl import load_workbook
    from io import BytesIO
    entries = records({'自动化项目': [['', '分类','任务','完成日期','责任人','12.09'],
                                    ['1','设备','调试','2026.12.05','甲','待确认'],
                                    ['','','验收','2026/12','乙','']]})
    first,second = (e['patch'] for e in entries)
    assert first['due']=='2026-12-05' and first['feedback']=='待确认'
    assert second['area']=='设备' and second['due']=='2026/12'
    grant={'pages':['construction']}
    with pytest.raises(HTTPException):
        center.change('construction',first,{'codes':['P1']},'a',grant)
    changed=center.change('construction',first,{'codes':['P1'],'feedback':'已复核'},'a',dict(grant,editConstruction=True))
    assert changed['history'][0]['old']['feedback']=='待确认'
    assert changed['codes']==['P1']
    monkeypatch.setattr(routes_center,'actor',lambda req: ('a',grant))
    monkeypatch.setattr(center,'rows',lambda book:[dict(changed,id='x',title='=SUM(A1)'),dict(second,id='y')])
    response=routes_center.export_construction(None,['x'])
    sheet=load_workbook(BytesIO(response.body)).active
    assert sheet.max_row==2 and sheet['C2'].data_type=='s' and sheet['L2'].value=='P1'
    grant.clear()
    with pytest.raises(HTTPException):
        routes_center.export_construction(None,['x'])


def test_meeting_feedback_formatting_is_scoped():
    grant = {'pages':['meetings']}
    row = dict(title='合成事项',owners=['u'],due='2026-12-21')
    style = dict(start=0,end=2,bold=True,color='red')
    patch = dict(feedback='已核对',feedbackStyles=[style],due='2026-12-23')
    changed = center.change('meetings',row,patch,'u',grant)
    assert changed['review']=='待复核' and changed['feedbackStyles']==[style]
    assert changed['originalDue']=='2026-12-21' and changed['due']=='2026-12-23'
    plain = center.change('meetings',changed,dict(feedback='复核完成'),'u',grant)
    assert plain['feedbackStyles']==[]
    for uid, extra, code in [('other',{},403), ('u',dict(removed=True),403), ('u',dict(originalDue=''),403),
                             ('u',dict(feedbackStyles=[dict(style,end=10)]),422),
                             ('u',dict(feedbackStyles=[dict(style,color='invalid')]),422)]:
        with pytest.raises(HTTPException) as error:
            center.change('meetings',row,{**patch,**extra},uid,grant)
        assert error.value.status_code == code
    with pytest.raises(HTTPException) as error:
        center.change('meetings',row,{'feedbackStyles':[]},'u',grant)
    assert error.value.status_code == 422


def test_limited_access_requires_selected_projects():
    grant = {'manager': True}
    patch = dict(userId='u', pages=['overview'], limited=True, codes=[])
    with pytest.raises(HTTPException) as error:
        center.change('access', {}, patch, 'admin', grant)
    assert error.value.status_code == 422
    assert center.change('access', {}, {**patch, 'codes': ['P1']}, 'admin', grant)['codes'] == ['P1']
    assert center.change('access', {}, dict(userId='u', pages=['overview'], limited=False, codes=[]), 'admin', grant)['limited'] is False


def test_meeting_editor_updates_all_meeting_progress_only():
    row = dict(title='他人事项', owners=['owner'], due='2026-12-21', feedbackStyles=[])
    grant = {'pages': ['meetings'], 'editMeetings': True}
    changed = center.change('meetings', row, {'status': '进行中', 'progress': '0.5', 'due': '2026-12-25',
                                              'feedback': '更新'}, 'editor', grant)
    assert changed['review'] == '待复核' and changed['progress'] == '0.5' and changed['originalDue'] == '2026-12-21'
    for patch in ({'title': '改标题'}, {'owners': ['editor']}, {'removed': True}, {'review': '通过'}, {'codes': ['P1']}):
        with pytest.raises(HTTPException) as error:
            center.change('meetings', row, patch, 'editor', grant)
        assert error.value.status_code == 403
    for blocked in ({'pages': ['overview'], 'editMeetings': True}, {'pages': ['meetings'], 'readAll': True}):
        with pytest.raises(HTTPException) as error:
            center.change('meetings', row, {'feedback': 'x'}, 'u', blocked)
        assert error.value.status_code == 403
    with pytest.raises(HTTPException) as error:
        center.change('meetings', {}, {'title': '新增'}, 'editor', grant)
    assert error.value.status_code == 403
    assert center.visible('meetings', row, 'editor', grant)
    grants = center.effective_grants([], [dict(title='会议维护', members=['editor'], pages=['meetings'], editMeetings=True)])
    assert grants['editor']['editMeetings'] and center.visible('meetings', row, 'editor', grants['editor'])
    with pytest.raises(HTTPException) as error:
        center.change('roles', {}, {'title': '会议维护', 'members': ['editor'], 'pages': ['meetings'],
                                    'editMeetings': 'yes'}, 'admin', {'manager': True})
    assert error.value.status_code == 422


def test_daily_owner_updates_progress_and_manager_updates_all():
    row = dict(title='日常跟进', owners=['u'], due='2026-12-21')
    style = dict(start=0,end=2,bold=True,color='green')
    patch = dict(feedback='已核对',feedbackStyles=[style])
    grant = {'pages':['daily'], 'autoDaily':True}
    changed = center.change('daily',row,patch,'u',grant)
    assert changed['feedbackStyles']==[style] and 'review' not in changed
    assert center.change('daily',row,dict(status='进行中',progress='0.5',due='2026-12-23'),'u',grant)['progress'] == '0.5'
    for extra in ({'title':'伪造'},{'owners':['u']},{'removed':True},{'department':'x'}):
        with pytest.raises(HTTPException) as error:
            center.change('daily',row,extra,'u',grant)
        assert error.value.status_code == 403
    for uid, other in (('other',grant),('u',{'pages':['meetings'],'readAll':True}),('u',{})):
        with pytest.raises(HTTPException) as error:
            center.change('daily',row,patch,uid,other)
        assert error.value.status_code == 403
    manager = {'manager':True}
    managed = center.change('daily',row,patch,'m',manager)
    assert managed['feedbackStyles']==[style] and 'review' not in managed
    assert managed['history'][-1]['new']==patch
    with pytest.raises(HTTPException) as error:
        center.change('daily',managed,dict(feedback='短',feedbackStyles=[style]),'m',manager)
    assert error.value.status_code == 422
    plain = center.change('daily',managed,dict(feedback='补充说明',due='2026-12-23'),'m',manager)
    assert plain['feedbackStyles']==[] and plain['originalDue']=='2026-12-21'


def test_feedback():
    row = dict(title='任务', owners=['a','b'])
    g = dict(pages=['meetings'])
    for uid, patch in [('c', {'feedback':'伪造'}), ('a', {'names':'本人'}), ('a', {'owners':['a']})]:
        with pytest.raises(HTTPException) as exc:
            center.change('meetings', row, patch, uid, g)
        assert exc.value.status_code == 403
    changed = center.change('meetings', row, {'feedback':'完成'}, 'b', g)
    assert changed['review'] == '待复核' and changed['history'][0]['actor'] == 'b'


def test_atomic_duplicate(monkeypatch):
    class Connection:
        committed = False
        def cursor(self):
            return nullcontext(self)
        def execute(self, sql, args):
            self.key = args[1]
        def fetchone(self):
            return {'version':2} if self.key == 'existing' else None
        def commit(self):
            self.committed = True
    db = Connection()
    monkeypatch.setattr(center.engine,'get_conn',lambda: nullcontext(db))
    for version in (0,1):
        with pytest.raises(HTTPException) as exc:
            center.save_batch('a', {'manager':True}, [
                dict(book='minutes', id='new', version=0, patch={'title':'LA114'}),
                dict(book='meetings', id='existing', version=version, patch={'title':'重复'})])
        assert exc.value.status_code == 409 and not db.committed


@pytest.mark.parametrize('days,normal,urgent', [
    (16,'',''),(15,'低','中'),(8,'低','中'),(7,'中','高'),(4,'中','高'),(3,'高','高'),
    (0,'高','高'),(-1,'高','严重'),(-7,'高','严重'),(-8,'严重','严重')])
def test_levels(days,normal,urgent):
    today = date(2026,12,14)
    item = {'due':str(today+timedelta(days=days))}
    assert center.risk(item,today) == normal
    assert center.risk(dict(item,priority=1),today) == urgent
    for status in ('关闭','已完成'):
        assert not center.risk(dict(item,status=status),today)
    assert not center.risk({'due':'TBD'},today)


def test_center_roles():
    direct = [{'id':'a', 'limited':True, 'codes':['P1']}]
    roles = [dict(members=['a'],pages=['progress']),dict(members=['a','b'],pages=['meetings'])]
    grants = center.effective_grants(direct, roles)
    assert center.pages(grants['a']) == ['progress','meetings']
    assert grants['a']['limited'] and grants['a']['codes'] == ['P1']
    assert center.pages(grants['b']) == ['meetings']
    assert 'b' not in center.effective_grants(direct, roles[:1])
    with pytest.raises(HTTPException):
        center.change('roles', {}, {'title':'test','members':['a']}, 'a', grants['a'])
    with pytest.raises(HTTPException):
        center.change('roles', dict(title='管理',manager=True,members=['a']), {'members':[]}, 'a', {'manager':True})


def test_weekly(monkeypatch):
    sent = set()
    data = dict(roles=[], access=[dict(id='p', manager=True),dict(id='a', pages=['meetings']),dict(id='b',pages=['meetings'])],
                meetings=[dict(id='1',due='2026-12-01',owners=['a','b'])],
                daily=[dict(id='2',due='2026-12-15',owners=['a'])])
    monkeypatch.setattr(push, 'rows', data.get)
    monkeypatch.setattr(push, 'recipients', lambda: data['access'])
    monkeypatch.setattr(push, 'already_sent', lambda *args: sent)
    monkeypatch.setattr(push, 'push_lock', lambda week:nullcontext())
    monkeypatch.setattr(push.config,'PUSH_BOARD_URL','https://example.invalid')
    calls = []
    class Fake:
        configured = True
        def send_markdown(self, ids,title,text):
            calls.append((ids[0],text))
            if ids == ['a'] and len(calls) == 1:
                raise RuntimeError
            return 'test-task'
    monkeypatch.setattr(push,'WorkNotifier', Fake)
    monkeypatch.setattr(push,'record',lambda *args: sent.add(args[2]) if args[5] else None)
    now = datetime(2026,12,14,10)
    with pytest.raises(RuntimeError):
        push.run(now,True)
    assert sent == {'b','p'}
    assert push.run(now,True) == 1 and push.run(now,True) == 0
    assert calls[2][1].count('meetings/1') == 1 and 'daily/2' in calls[2][1]
    assert 'daily/2' not in calls[0][1]


def test_space_denial_applies_to_reminder_and_direct_link(monkeypatch):
    data = dict(access=[dict(id='blocked', manager=True)], roles=[dict(members=['open'], pages=['meetings'])],
                spaces=[dict(id='blocked', center=False)], administrators=[dict(admins=['super'])])
    monkeypatch.setattr(center, 'rows', data.get)
    monkeypatch.setattr(center, 'meeting_owners', lambda uid=None: {'blocked'})
    monkeypatch.setattr(center, 'daily_owners', lambda uid=None: set())
    assert center.rights('blocked') == {}
    assert center.space_admin('super') and not center.space_admin('blocked')
    assert set(center.active_grants()) == {'open'}
    assert not push.batches(date(2026, 12, 14), center.active_grants().values(), [],
                            [dict(id='2', due='2026-12-15', owners=['blocked'])])
    monkeypatch.setattr(deps, 'principal_from_request', lambda req: Principal('blocked', '测试'))
    monkeypatch.setattr(routes_center, 'auth_enabled', lambda: True)
    client = TestClient(app)
    for path in ['spaces', 'administrators', 'engineering45', 'rows/meetings']:
        assert client.get('/api/center/' + path).status_code == 403


def test_internal_center_reminders(monkeypatch):
    import config
    from scripts.push_issue_reminder import PushBusy
    monkeypatch.setattr(config, 'PM_API_KEY', 'test-only')
    calls = []
    monkeypatch.setattr(push, 'run', lambda now, commit: calls.append(commit) or 3)
    client = TestClient(app)
    path = '/internal/center-weekly-reminders'
    headers = {'X-API-Key': 'test-only'}
    assert client.post(path, json={'commit': True}).status_code == 403
    assert client.post(path, headers=headers, json={'commit': 'true'}).status_code == 422
    assert client.post(path, headers=headers, json={}).json() == {'committed': False, 'recipients': 3}
    assert client.post(path, headers=headers, json={'commit': True}).status_code == 200
    assert calls == [False, True]

    def busy(*args):
        raise PushBusy()
    monkeypatch.setattr(push, 'run', busy)
    assert client.post(path, headers=headers, json={}).status_code == 409


def test_directory_version_and_self_protection(monkeypatch):
    from api import routes_center as rc
    from unittest.mock import MagicMock
    conn = MagicMock()
    monkeypatch.setattr(rc.engine, 'get_conn', lambda: conn)
    monkeypatch.setattr(rc, 'roster', lambda: [dict(id=k, name=k) for k in ['a', 'b']])
    state = {'admins': ['a']}
    monkeypatch.setattr(rc, 'locked', lambda cur, dataset, key: (state, 1))
    writes = []
    monkeypatch.setattr(rc, 'store', lambda *args: writes.append(args[1]))
    for user, target, version, action, status in [('b', 'b', 1, 'add', 403), ('a', 'a', 1, 'remove', 422),
                                                   ('a', 'b', 0, 'add', 409)]:
        with pytest.raises(HTTPException) as error:
            rc.update_directory(user, rc.AdminChange(id=target, version=version, action=action))
        assert error.value.status_code == status
    assert not writes
    rc.update_directory('a', rc.AdminChange(id='b', version=1, action='add'))
    rc.update_directory('b', rc.SpaceChange(id='a', version=1, board=False, center=True))
    assert writes == ['center_administrators', 'center_spaces', 'center_administrators']
    assert len(state['events']) == 2


def test_init_does_not_overwrite(monkeypatch):
    from scripts.init_center import initialize
    from unittest.mock import MagicMock
    conn = MagicMock()
    monkeypatch.setattr(center.engine, 'get_conn', lambda: conn)
    with pytest.raises(ValueError, match='未覆盖'):
        initialize({'roles': {'a': {}}}, 'admin', True)
    conn.__enter__.return_value.commit.assert_not_called()


def test_engineering_save_permissions_and_conflict(monkeypatch):
    from unittest.mock import MagicMock
    rc = routes_center
    grant = {'pages': ['construction']}
    monkeypatch.setattr(deps, 'principal_from_request', lambda request: Principal('user', '测试工程'))
    monkeypatch.setattr(deps, 'client_ip', lambda request: '127.0.0.1')
    monkeypatch.setattr(rc, 'actor', lambda request: ('user', grant))
    monkeypatch.setattr(rc.engine, 'get_conn', MagicMock())
    monkeypatch.setattr(rc, 'locked', lambda *args: ({'engineeringBoard': {}, 'progressBooks': {}}, 4))
    writes = []
    monkeypatch.setattr(rc, 'store', lambda *args: writes.append(args[3]))
    body = {'changes': {'progressBooks': {}}, 'version': 4}
    for editor in (False, True):
        grant['editConstruction'] = editor
        with pytest.raises(HTTPException) as err:
            rc.save_engineering(None, body)
        assert err.value.status_code == 403
    body.update(changes={'progressEdits': {'8': {}}}, version=3)
    with pytest.raises(HTTPException) as err:
        rc.save_engineering(None, body)
    assert err.value.status_code == 409 and not writes
    body['version'] = 4
    assert rc.save_engineering(None, body)['revision'] == 5
    assert writes[0]['progressBooks'] == {}


def test_roster_excludes_departed_recipients(monkeypatch):
    from unittest.mock import MagicMock
    conn = MagicMock()
    conn.__enter__.return_value.cursor.return_value.__enter__.return_value.fetchall.return_value = [{'user_id': 'current'}]
    monkeypatch.setattr(center.engine, 'get_conn', lambda: conn)
    monkeypatch.setattr(push, 'active_grants', lambda: {k: {'id': k} for k in ('current', 'gone')})
    assert push.recipients() == [{'id': 'current'}]


@pytest.mark.parametrize('target', ['super', 'other'])
def test_portal_module_grants_are_scoped(monkeypatch, target):
    from unittest.mock import MagicMock
    from pydantic import ValidationError
    rc = routes_center
    monkeypatch.setattr(rc.engine, 'get_conn', MagicMock())
    monkeypatch.setattr(rc, 'roster', lambda: [dict(id=k, name=k) for k in ['super', 'other']])
    monkeypatch.setattr(rc, 'project_codes', lambda: ['P1'])
    data = {'center_administrators': ({'admins':['super']}, 1), 'center_spaces': ({}, 1),
            'center_access': ({'manager':False, 'editConstruction':True}, 2)}
    monkeypatch.setattr(rc, 'locked', lambda cur, dataset, key: data[dataset])
    writes = {}
    monkeypatch.setattr(rc, 'store', lambda cur, dataset, key, row, *rest: writes.update({dataset:row}))
    payload = dict(id=target, version=1, center=True, board=True)
    modules = dict(version=2, pages=['overview'], limited=True, codes=['P1'])
    for flag in ['manager', 'editConstruction', 'readAll', 'editZeyu']:
        with pytest.raises(ValidationError):
            rc.SpaceChange(**payload, modules={**modules, flag:True})
    for override, status in [({'pages':['daily']},422), ({'codes':['unknown']},422),
                              ({'codes':[]},422), ({'version':1},409)]:
        with pytest.raises(HTTPException) as err:
            rc.update_directory('super', rc.SpaceChange(**payload, modules={**modules, **override}))
        assert err.value.status_code == status
    writes.clear()
    rc.update_directory('super', rc.SpaceChange(**payload, modules=modules))
    saved = writes['center_access']
    assert saved['userId'] == target and saved['codes'] == ['P1'] and saved['limited']
    assert saved['editConstruction'] and not saved['manager']
    assert saved['pages'] == ['overview'] and saved['history'][0]['actor'] == 'super'
    assert set(writes) == {'center_access', 'center_spaces', 'center_administrators'}


@pytest.mark.parametrize('target', ['super', 'other'])
def test_portal_manager_switch_and_restore(monkeypatch, target):
    from unittest.mock import MagicMock
    from pydantic import ValidationError
    rc = routes_center
    monkeypatch.setattr(rc.engine, 'get_conn', MagicMock())
    monkeypatch.setattr(rc, 'roster', lambda: [dict(id=k, name=k) for k in ['super', 'other']])
    before = dict(userId=target, pages=['overview'], limited=True, codes=['P1'], editZeyu=True)
    records = {'center_administrators': ({'admins': ['super']}, 1), 'center_spaces': ({'board':True}, 2),
               'center_access': (before.copy(), 3)}
    monkeypatch.setattr(rc, 'locked', lambda cur, dataset, key: records[dataset])
    def store(cur, dataset, key, row, actor, version):
        assert actor == 'super' and dataset in records
        records[dataset] = row, version + 1
    monkeypatch.setattr(rc, 'store', store)
    def change(enabled, version=3, center=True):
        return rc.SpaceChange(id=target, version=version-1, board=True, center=center,
                              modules={'version':version, 'manager':enabled})
    with pytest.raises(ValidationError):
        change('true')
    for user, command, status in [('other', change(True), 403), ('super', change(True, center=False), 422),
                                  ('super', change(True, 2), 409)]:
        with pytest.raises(HTTPException) as error:
            rc.update_directory(user, command)
        assert error.value.status_code == status
    rc.update_directory('super', change(True))
    saved = records['center_access'][0]
    assert saved['manager'] and center.pages(saved) == list(center.PAGES)
    assert saved['history'][0]['new'] == {'manager': True}
    assert records['center_administrators'][0]['admins'] == ['super']
    assert '授予个人项管' in records['center_administrators'][0]['events'][0]['action']
    rc.update_directory('super', change(False, 4))
    restored = records['center_access'][0]
    assert not restored['manager'] and center.pages(restored) == ['overview']
    assert all(restored[key] == value for key, value in before.items())
    assert records['center_spaces'][0] == {'board': True, 'center': True}
    assert '撤销个人项管' in records['center_administrators'][0]['events'][0]['action']
    combined = center.effective_grants([dict(restored, id=target)], [dict(manager=True, members=[target])])
    assert combined[target]['manager']


def test_center_manager_cannot_use_portal_grant(monkeypatch):
    monkeypatch.setattr(routes_center, 'actor', lambda request: ('pmo', {'manager':True}))
    monkeypatch.setattr(routes_center, 'auth_enabled', lambda: True)
    monkeypatch.setattr(center, 'space_admin', lambda uid: False)
    response = TestClient(app).post('/api/center/spaces', json=dict(
        id='pmo', version=1, center=True, board=True, modules=dict(version=0, manager=True)))
    assert response.status_code == 403


def test_workspace_identity_uses_own_session_and_roles(monkeypatch):
    monkeypatch.setattr(deps, 'principal_from_request', lambda request: Principal('u', '当前成员'))
    monkeypatch.setattr(deps, 'grant_for_principal', lambda principal: None)
    monkeypatch.setattr(routes_center, 'auth_enabled', lambda: True)
    roles = [dict(title='会议责任人', members=['u'], pages=['meetings']),
             dict(title='研发项目查看', members=['u'], pages=['overview']),
             dict(title='项目管理部', members=['other'], manager=True)]
    monkeypatch.setattr(center, 'rows', lambda book: roles if book == 'roles' else [])
    monkeypatch.setattr(center, 'daily_owners', lambda uid=None: set())
    result = TestClient(app).get('/api/center').json()
    assert result['displayName'] == '当前成员'
    assert result['roleNames'] == ['会议责任人', '研发项目查看']
    assert not result['manager'] and result['pages'] == ['overview', 'meetings']


def test_history_owner_portal_isolation_and_reassignment(monkeypatch):
    import copy
    accounts = {'a', 'b', 'c', 'blocked'}
    old = dict(id='old', title='历史事项', owners=['a', 'b'], status='关闭', history=[{'actor':'admin'}])
    other = dict(id='other', title='其他事项', owners=['b'], due='2026-12-18')
    books = dict(access=[dict(id='a', pages=['progress'], readAll=True)], roles=[],
                 spaces=[dict(id='blocked', center=False)], administrators=[],
                 meetings=[old, other, dict(id='text', names='同名', owners=[]),
                           dict(id='x', owners=['gone', 'blocked'])], daily=[dict(id='daily', title='日常事项', owners=['c'])])

    def owners_of(book):
        def bound(uid=None):
            found = {o for r in books[book] if not r.get('removed') for o in r['owners']}
            return found & (accounts if uid is None else accounts & {uid})
        return bound

    monkeypatch.setattr(center, 'rows', lambda book: copy.deepcopy(books[book]))
    monkeypatch.setattr(center, 'meeting_owners', owners_of('meetings'))
    monkeypatch.setattr(center, 'daily_owners', owners_of('daily'))
    monkeypatch.setattr(routes_center, 'auth_enabled', lambda: True)
    monkeypatch.setattr(deps, 'principal_from_request', lambda req: Principal('a', '同名'))
    monkeypatch.setattr(deps, 'grant_for_principal', lambda principal: None)
    client = TestClient(app)
    assert center.pages(center.rights('a')) == ['progress','meetings']
    assert center.pages(center.rights('b')) == ['meetings']
    assert center.pages(center.rights('c')) == ['daily']
    assert not center.rights('gone') and not center.rights('blocked')
    daily_grant = center.rights('c')
    assert center.visible('daily', books['daily'][0], 'c', daily_grant)
    assert not center.visible('daily', dict(books['daily'][0], owners=['a']), 'c', daily_grant)
    assert center.change('daily', books['daily'][0], {'progress':'0.5'}, 'c', daily_grant)['progress'] == '0.5'
    assert client.get('/api/center').json()['roleNames'] == ['会议责任人（自动）']
    assert [r['id'] for r in client.get('/api/center/rows/meetings').json()] == ['old']
    for path in ('rows/daily','rows/minutes','rows/roles','recycle/meetings','spaces','people'):
        assert client.get('/api/center/'+path).status_code == 403
    grant = center.rights('a')
    assert center.change('meetings', old.copy(), {'feedback':'进展'}, 'a', grant)['review'] == '待复核'
    for patch in [{'owners':['a']}, {'title':'伪造'}, {'removed':True}, {'review':'通过'}, {'codes':['x']}]:
        with pytest.raises(HTTPException) as error:
            center.change('meetings', old, patch, 'a', grant)
        assert error.value.status_code == 403
    old['owners'] = ['b', 'c']
    assert center.pages(center.rights('a')) == ['progress']
    assert client.get('/api/center/rows/meetings').status_code == 403
    with pytest.raises(HTTPException):
        center.change('meetings', old, {'feedback':'旧权限'}, 'a', grant)
    assert center.pages(center.rights('c')) == ['meetings','daily']
    old['removed'] = True
    assert center.pages(center.rights('c')) == ['daily'] and center.pages(center.rights('b')) == ['meetings']
    old['removed'] = False
    assert center.pages(center.rights('c')) == ['meetings','daily']
    accounts.remove('c')
    assert not center.rights('c')
    assert books['access'] == [dict(id='a', pages=['progress'], readAll=True)]


def test_auto_meetings_directory_login_and_reminders(monkeypatch):
    from errors import AuthError
    books = dict(access=[], roles=[dict(title='手动角色', members=['all'], pages=['meetings'],readAll=True)],
                 spaces=[dict(id='blocked',center=False)], administrators=[])
    monkeypatch.setattr(center, 'rows', books.get)
    monkeypatch.setattr(center, 'meeting_owners', lambda uid=None: {'auto','blocked','all'} & ({uid} if uid else {'auto','blocked','all'}))
    monkeypatch.setattr(center, 'daily_owners', lambda uid=None: set())
    monkeypatch.setattr(routes_center, 'portal_admin', lambda request:'admin')
    monkeypatch.setattr(routes_center, 'roster', lambda: [dict(id=uid) for uid in ['auto','blocked','all']])
    monkeypatch.setattr(deps.PERMISSIONS, 'all_grants', lambda: {})
    monkeypatch.setattr(deps.DingTalkSSOClient, 'exchange_auth_code', lambda self, code: Principal(code, '同名'))
    monkeypatch.setattr(deps, 'grant_for_principal', lambda principal: None)
    monkeypatch.setattr(center.engine, 'mysql_configured', lambda: True)
    assert deps.authenticate_auth_code('auto', portal=True).user_id == 'auto'
    for code, portal in [('auto',False),('blocked',True),('other',True)]:
        with pytest.raises(AuthError):
            deps.authenticate_auth_code(code, portal=portal)
    auto,blocked,manual = routes_center.spaces(None)
    assert auto['center'] and not auto['board'] and auto['pages'] == auto['inherited'] == ['meetings']
    assert auto['roles'] == ['会议责任人（自动）'] and auto['modules']['pages'] == []
    assert not blocked['center'] and manual['roles'] == ['手动角色']
    grants = center.active_grants()
    assert grants['all']['readAll'] and not grants['auto']['readAll']
    tasks = [dict(id='1',due='2026-12-18',owners=['auto','blocked']),
             dict(id='2',due='2026-12-18',owners=['auto'],status='关闭')]
    groups = push.batches(date(2026,12,17), grants.values(), tasks, [])
    assert list(groups) == ['auto'] and list(groups['auto']) == ['meetings:1']


@pytest.fixture
def manager_directory(monkeypatch):
    from copy import deepcopy
    from unittest.mock import MagicMock
    records = {
        ('center_administrators','portal'): ({'admins':['super']},1),
        ('center_access','u'): (dict(pages=['overview'],limited=True,codes=['P1'],editZeyu=True),3),
        ('center_spaces','blocked'): (dict(center=False,board=True),2),
    }
    def rows(book):
        if book == 'roles':
            return [dict(title='项目管理部',manager=True,members=['pm']),
                    dict(title='研发查看',pages=['progress'],members=['blocked'])]
        return [dict(data,id=uid,version=v) for (name,uid),(data,v) in records.items() if name=='center_'+book]

    def store(cur, name, key, data, uid, version):
        records[name,key] = deepcopy(data),version+1

    monkeypatch.setattr(routes_center.engine,'get_conn',MagicMock())
    monkeypatch.setattr(routes_center,'locked',lambda cur,name,key:deepcopy(records.get((name,key),({},0))))
    monkeypatch.setattr(routes_center,'store',store)
    monkeypatch.setattr(routes_center,'roster',lambda:[dict(id=k,name=k,departments=[]) for k in ['u','pm','blocked','super']])
    monkeypatch.setattr(center,'rows',rows)
    monkeypatch.setattr(center,'meeting_owners',lambda uid=None:{'blocked','u'})
    monkeypatch.setattr(center,'daily_owners',lambda uid=None:set())
    monkeypatch.setattr(routes_center,'auth_enabled',lambda:True)
    monkeypatch.setattr(deps,'principal_from_request',lambda request:Principal(request.headers.get('test-user','pm'),'测试'))
    monkeypatch.setattr(deps.PERMISSIONS,'all_grants',lambda:pytest.fail('项管不应读取驾驶舱权限'))
    return TestClient(app), records


def test_manager_directory_is_center_only(manager_directory):
    client, records = manager_directory
    path = '/api/center/space-access'
    data = client.get(path).json()
    assert all('board' not in r and 'reader' not in r for r in data)
    assert data[0]['inherited'] == ['meetings'] and data[2]['portalDisabled']
    for route in ['spaces','spaces/projects','administrators']:
        assert client.get('/api/center/'+route).status_code == 403
    body = dict(id='u',version=0,center=True)
    for uid in ['u','blocked','super']:
        headers = {'test-user':uid}
        assert client.get(path,headers=headers).status_code == 403
        assert client.post(path,json=body,headers=headers).status_code == 403
    assert client.post(path,json=dict(body,id='pm')).status_code == 403
    for patch in [dict(board=False),dict(disabledBy='manager'),dict(modules=dict(version=3,manager=True)),
                  dict(modules=dict(version=3,pages=['daily'])),dict(modules=dict(version=3,pages=[],limited=False,codes=[])),
                  dict(modules=dict(version=3,pages=['progress'],editZeyu=True)),
                  dict(center=False,modules=dict(version=3,pages=[]))]:
        assert client.post(path,json={**body,**patch}).status_code == 422
    assert client.post(path,json=dict(body,modules=dict(version=1,pages=['progress']))).status_code == 409
    assert ('center_spaces','u') not in records
    assert records['center_administrators','portal'] == ({'admins':['super']},1)


@pytest.mark.parametrize('board_switch',[{}, {'board':False}, {'board':True}])
def test_manager_space_cycle_preserves_board_scope_and_owner(manager_directory,board_switch):
    client, records = manager_directory
    path = '/api/center/space-access'
    if board_switch:
        records['center_spaces','u'] = (dict(board_switch,center=True),1)
    version = int(bool(board_switch))
    body = dict(id='u',version=version,center=True,modules=dict(version=3,pages=['progress']))
    assert client.post(path,json=body).status_code == 200
    direct, revision = records['center_access','u']
    assert direct['pages'] == ['progress'] and direct['limited'] and direct['codes'] == ['P1'] and direct['editZeyu']
    assert revision == 4 and direct['history'][-1]['actor'] == 'pm'
    assert client.post(path,json=body).status_code == 409
    assert client.post(path,json=dict(id='u',version=version+1,center=False)).status_code == 200
    assert records['center_spaces','u'][0] == dict(board_switch,center=False,disabledBy='manager')
    assert not center.rights('u') and 'u' not in center.active_grants()
    assert not client.get(path).json()[0]['portalDisabled']
    assert client.post(path,json=dict(id='u',version=version+2,center=True)).status_code == 200
    assert records['center_spaces','u'][0] == dict(board_switch,center=True)
    assert center.pages(center.rights('u')) == ['progress','meetings']
    assert records['center_access','u'][1] == 4
    audit = records['center_administrators','portal'][0]
    assert audit['admins'] == ['super'] and audit['events'][0]['actor'] == 'pm'


def test_portal_disable_blocks_existing_and_stale_manager_changes(manager_directory):
    client, records = manager_directory
    path = '/api/center/space-access'
    for enabled in [True,False]:
        assert client.post(path,json=dict(id='blocked',version=2,center=enabled)).status_code == 403
    assert not center.rights('blocked')
    assert client.post(path,json=dict(id='u',version=0,center=False)).status_code == 200
    portal = dict(id='u',version=1,board=True,center=False)
    headers = {'test-user':'super'}
    assert client.post('/api/center/spaces',headers=headers,json=portal).status_code == 200
    for version in [1,2]:
        body = dict(id='u',version=version,center=True,modules=dict(version=3,pages=['overview']))
        assert client.post(path,json=body).status_code == 403
    assert records['center_spaces','u'] == ({'board':True,'center':False},2)
    assert records['center_access','u'][1] == 3
    assert not center.rights('u') and 'u' not in center.active_grants()
    assert client.get('/api/center/rows/meetings',headers={'test-user':'u'}).status_code == 403
    assert client.post('/api/center/spaces',headers=headers,json=dict(portal,center=True,version=2)).status_code == 200
    assert center.pages(center.rights('u')) == ['overview','meetings']
    records['center_spaces','pm'] = (dict(center=False),1)
    assert client.get(path).status_code == client.post(path,json=body).status_code == 403


def test_manager_revoked_during_save_or_preview_cannot_authorize(manager_directory,monkeypatch):
    client, records = manager_directory
    path = '/api/center/space-access'
    body = dict(id='u',version=0,center=True)
    original = routes_center.locked

    def lock_after_revoke(cur, name, key):
        if name == 'center_administrators':
            records['center_spaces','pm'] = (dict(center=False),1)
        return original(cur,name,key)

    monkeypatch.setattr(routes_center,'locked',lock_after_revoke)
    assert client.post(path,json=body).status_code == 403
    assert ('center_spaces','pm') in records
    monkeypatch.setattr(routes_center,'auth_enabled',lambda:False)
    assert client.get(path).status_code == client.post(path,json=body).status_code == 403
    assert ('center_spaces','u') not in records
    assert records['center_administrators','portal'] == ({'admins':['super']},1)


def test_center_log_roles_and_disabled(manager_directory,monkeypatch):
    from data import center_log
    from types import SimpleNamespace
    client, records = manager_directory
    path = '/api/center/action-log'
    monkeypatch.setattr(deps,'grant_for_principal',lambda p:SimpleNamespace(role='Admin',scope='all',effective_pages=['log']))
    hits = []
    monkeypatch.setattr(center_log,'entries',lambda names:hits.append(True) or [])
    for uid,allowed in [('super',True),('pm',True),('u',False),('board-only',False),('blocked',False)]:
        headers={'test-user':uid}
        ctx=client.get('/api/center',headers=headers).json()
        assert ctx['viewLog'] is allowed and 'log' not in ctx['pages']
        if uid=='super':
            assert ctx['pages']==[] and not ctx['manager']
            assert client.get('/api/center/rows/meetings',headers=headers).status_code==403
        for query in ('','?export=true'):
            assert client.get(path+query,headers=headers).status_code==(200 if allowed else 403)
        assert client.get('/api/center/rows/activity',headers=headers).status_code==403
    for uid in ('super','pm'):
        records['center_spaces',uid]=({'center':False},1)
        headers={'test-user':uid}
        assert not client.get('/api/center',headers=headers).json()['viewLog']
        assert client.get(path,headers=headers).status_code==403
        assert client.post('/api/center/visit',headers=headers,json={}).status_code==403
    assert len(hits)==4
    monkeypatch.setattr(deps,'principal_from_request',lambda req:None)
    assert client.get(path).status_code==401


def test_center_log_filters_sort_and_limits(manager_directory,monkeypatch):
    from data import center_log
    client, _=manager_directory
    path='/api/center/action-log'
    def events(names):
        return [dict(t='2026-12-17T16:01:00+00:00',who='项目甲',ip='',pg='统筹中心',act='进入空间',det=str(i))
                for i in range(802)]+[dict(t='2026-12-17 08:00:00',who='乙',ip='',pg='统筹中心',act='进入空间',det='历史')]
    monkeypatch.setattr(center_log,'entries',events)
    response=client.get(path,params=dict(start_date='2026-12-18',end_date='2026-12-18',actor=' 甲 ',page=2))
    result=response.json()
    assert response.headers['cache-control']=='no-store'
    assert result['total']==802 and len(result['items'])==50 and result['items'][0]['t']=='2026-12-18 00:01:00'
    assert result['items'][0]['det']=='751'
    assert client.get(path+'?sort=t&direction=asc').json()['items'][0]['who']=='乙'
    assert client.get(path+'?actor=乙&export=true').json()['total']==1
    assert len(client.get(path+'?export=true').json()['items'])==800
    for query in ('?page=-1','?sort=payload','?start_date=2026-12-18&end_date=2026-12-17'):
        assert client.get(path+query).status_code==422


def test_center_log_sources_are_scoped(monkeypatch):
    import json
    from unittest.mock import MagicMock
    from data import center_log
    conn=MagicMock()
    cur=conn.__enter__.return_value.cursor.return_value.__enter__.return_value
    monkeypatch.setattr(center.engine,'get_conn',lambda:conn)
    t='2026-12-17 12:00:00'
    history=[dict(time=t,actor='u',new=patch,old={}) for patch in [
        dict(title='测试事项',text='会议原文保密'),dict(feedback='反馈正文保密'),dict(removed=True),dict(removed=False)]]
    cur.fetchall.return_value=[dict(dataset='center_meetings',row_key='a',title='测试事项',history=json.dumps(history))]
    events=[dict(time=t,actor='超级管理员',target='乙',action=action) for action in [
        '驾驶舱关闭，统筹中心开启','添加超级管理员','项管关闭统筹中心']]
    books=dict(administrators=[dict(events=events)],activity=[dict(t=t,who='甲',ip='127.0.0.1',pg='工程建设项目',act='更新',det='工程看板')])
    monkeypatch.setattr(center,'rows',books.__getitem__)
    result=list(center_log.entries({'u':'甲'}))
    sql, parameters=cur.execute.call_args.args
    assert 'board_action_log' not in sql and all(k.startswith('center_') for k in parameters)
    assert result[0]['who']=='甲' and result[0]['ip']==''
    assert [r['act'] for r in result]==['新增','反馈进度','移入回收站','恢复','项管关闭统筹中心','统筹中心开启','更新']
    assert all(k not in str(result) for k in ('驾驶舱','添加超级管理员','保密'))


def test_center_log_visit_and_change_identity(manager_directory):
    import json
    client,_=manager_directory
    conn=center.engine.get_conn().__enter__.return_value
    cur=conn.cursor.return_value.__enter__.return_value
    assert client.post('/api/center/visit',json={'who':'伪造','ip':'伪造'}).status_code==200
    dataset,_,payload,uid=cur.execute.call_args.args[1]
    entry=json.loads(payload)
    assert dataset=='center_activity' and uid=='pm' and entry['who']=='测试' and entry['ip']=='testclient'
    assert entry['act']=='进入空间'
    cur.fetchone.return_value=None
    assert client.post('/api/center/save',json=[dict(book='meetings',id='m',version=0,patch=dict(title='新增事项'))]).status_code==200
    h=json.loads(cur.execute.call_args.args[1][2])['history'][0]
    assert h['actorName']=='测试' and h['actor']=='pm' and h['ip']=='testclient'
