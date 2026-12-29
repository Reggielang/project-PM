import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Card, Input, Space, Spin, Typography } from 'antd';
import { useBoard } from '../../app/BoardProvider';
import { request } from '../../api/client';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { RoleEditor } from './RoleEditor';
import { MemberEditor } from './MemberEditor';
import type { Person, PermissionsMeta, Role } from './types';
import { roleName } from './types';

export function PermissionsPage() {
  const { bootstrap } = useBoard(), { modal } = App.useApp();
  const [meta, setMeta] = useState<PermissionsMeta | null>(null), [roles, setRoles] = useState<Role[]>([]), [selected, setSelected] = useState('');
  const [members, setMembers] = useState<Person[]>([]), [people, setPeople] = useState<Person[]>([]), [person, setPerson] = useState<Person | null>(null);
  const [query, setQuery] = useState(''), [dirty, setDirty] = useState(false), [error, setError] = useState(''), [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0), memberGeneration = useRef(0), searchGeneration = useRef(0);
  const [memberRevision, setMemberRevision] = useState(0);
  const allowed = !!bootstrap?.canManagePermissions;
  const loadRoles = useCallback(async (resetPolicy = false) => {
    const data = await request<{ roles: Role[] }>('/api/admin/roles'); setRoles(data.roles);
    if (resetPolicy) setRevision((previous) => previous + 1);
    setMemberRevision((previous) => previous + 1);
    return data.roles;
  }, []);
  useEffect(() => {
    if (!allowed) { setLoading(false); return; }
    let active = true;
    void Promise.all([request<PermissionsMeta>('/api/admin/permissions/meta'), request<{ roles: Role[] }>('/api/admin/roles')])
      .then(([metadata, data]) => { if (active) { setMeta(metadata); setRoles(data.roles); setSelected(data.roles[0]?.role ?? ''); } })
      .catch((failure) => { if (active) setError((failure as Error).message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [allowed]);
  useEffect(() => {
    if (!selected || !allowed) return;
    const current = ++memberGeneration.current;
    setMembers([]);
    void request<{ members: Person[] }>(`/api/admin/roles/${encodeURIComponent(selected)}/members`)
      .then((data) => { if (current === memberGeneration.current) setMembers(data.members); })
      .catch((failure) => { if (current === memberGeneration.current) setError((failure as Error).message); });
    return () => { memberGeneration.current++; };
  }, [selected, allowed, memberRevision]);
  useEffect(() => {
    const current = ++searchGeneration.current;
    setPeople([]);
    if (!query.trim() || !allowed) return;
    const timer = setTimeout(() => {
      void request<{ people: Person[] }>(`/api/admin/permissions?q=${encodeURIComponent(query.trim())}`)
        .then((data) => { if (current === searchGeneration.current) setPeople(data.people); })
        .catch((failure) => { if (current === searchGeneration.current) setError((failure as Error).message); });
    }, 250);
    return () => { clearTimeout(timer); searchGeneration.current++; };
  }, [query, allowed]);
  useEffect(() => {
    if (!dirty && !person) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', guard); return () => window.removeEventListener('beforeunload', guard);
  }, [dirty, person]);
  function select(role: string) {
    if (role === selected) return;
    const change = () => { setSelected(role); setDirty(false); setQuery(''); setPerson(null); setError(''); };
    if (dirty) modal.confirm({ title: '角色权限尚未保存，是否放弃？', okText: '放弃修改', cancelText: '继续编辑', onOk: change }); else change();
  }
  async function openPerson(userId: string) {
    try { setPerson(await request<Person>(`/api/admin/permissions/${encodeURIComponent(userId)}`)); setError(''); }
    catch (failure) { setError((failure as Error).message); }
  }
  if (!allowed) return <Alert type="error" title="仅Admin可管理权限。" />;
  const role = roles.find((item) => item.role === selected);
  return <section className="permissions-page"><UnsavedChangesGuard dirty={dirty || !!person} />
    <Typography.Title level={3}>角色权限管理</Typography.Title>
    <Typography.Paragraph type="secondary">先选角色，再管理该角色的成员和统一权限。保存后，该角色所有成员的下一次请求立即生效。</Typography.Paragraph>
    {error && <Alert type="error" showIcon title={error} />}
    {loading ? <Spin /> : <div className="permissions-grid"><Card title="角色" size="small"><Space orientation="vertical" style={{ width: '100%' }}>
      {roles.map((item) => <Button block type="text" className={item.role === selected ? 'permission-role selected' : 'permission-role'} key={item.role} onClick={() => select(item.role)}><strong>{roleName(item.role)}</strong><span className="permission-role-count">{item.memberCount} 人</span></Button>)}
    </Space></Card><Card title={roleName(selected) || '角色详情'} size="small">
      {role?.missingPolicy ? <Alert type="warning" title="该角色尚无策略，请先完成角色策略迁移。" /> : role && meta && <>
        <Typography.Paragraph type="secondary">当前 {role.memberCount} 名成员 · 同一角色使用同一份权限</Typography.Paragraph><Typography.Title level={5}>角色权限</Typography.Title><RoleEditor key={`${selected}-${revision}`} role={role} meta={meta} onDirty={setDirty} onSaved={async () => { await loadRoles(true); setDirty(false); }} />
        {selected === '所长' && <Typography.Paragraph type="secondary">所长仅限一人。更换前需先将现任所长转至其他角色。</Typography.Paragraph>}
        <hr className="permission-divider" /><Typography.Title level={5}>角色成员</Typography.Title>
        <div className="permission-members">{members.length ? members.map((member) => <Button key={member.userId} type="text" className="permission-person" aria-label={`${member.displayName} · ${member.userId}`} onClick={() => void openPerson(member.userId)}><strong>{member.displayName} · {member.userId}</strong><small>{member.inRoster ? member.departments.join('、') : '未在花名册'}</small></Button>) : <div className="permission-empty">该角色暂无成员</div>}</div>
        <label className="permission-search-label" htmlFor="permission-search">从花名册搜索人员，加入或转移到当前角色</label>
        <Input id="permission-search" aria-label="搜索人员" value={query} maxLength={191} placeholder="搜索姓名或 userId" onChange={(event) => setQuery(event.target.value)} />
        {!!people.length && <div className="permission-search-results">{people.map((item) => <Button key={item.userId} type="text" className="permission-person" aria-label={`${item.displayName} · ${item.userId}`} onClick={() => void openPerson(item.userId)}><strong>{item.displayName} · {item.userId}</strong><small>{item.grant ? `当前角色：${roleName(item.grant.role)}` : '未授权'}</small></Button>)}</div>}
      {person && meta && <MemberEditor key={person.userId} person={person} selectedRole={selected} meta={meta} onClose={() => setPerson(null)} onSaved={async () => { await loadRoles(); }} />}
      </>}
    </Card></div>}

  </section>;
}
