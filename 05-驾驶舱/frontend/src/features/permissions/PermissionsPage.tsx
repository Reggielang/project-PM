import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Card, Empty, Flex, Input, Listy, Space, Spin, Typography } from 'antd';
import { useBoard } from '../../app/BoardProvider';
import { request } from '../../api/client';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { RoleEditor } from './RoleEditor';
import { MemberEditor } from './MemberEditor';
import type { Person, PermissionsMeta, Role } from './types';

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
  return <section className="business-page"><UnsavedChangesGuard dirty={dirty || !!person} />
    <Typography.Title level={3}>角色权限管理</Typography.Title>
    <Typography.Paragraph type="secondary">先选角色，再管理成员和统一权限。保存后，同一角色所有成员的下一次请求立即生效。</Typography.Paragraph>
    {error && <Alert type="error" showIcon title={error} />}
    {loading ? <Spin /> : <div className="permissions-grid"><Card title="角色" size="small"><Space orientation="vertical" style={{ width: '100%' }}>
      {roles.map((item) => <Button block type={item.role === selected ? 'primary' : 'default'} key={item.role} onClick={() => select(item.role)}>{item.role} · {item.memberCount}人</Button>)}
    </Space></Card><Card title={selected || '角色详情'} size="small">
      {role?.missingPolicy ? <Alert type="warning" title="该角色尚无策略，请先完成角色策略迁移。" /> : role && meta && <>
        <RoleEditor key={`${selected}-${revision}`} role={role} meta={meta} onDirty={setDirty} onSaved={async () => { await loadRoles(true); setDirty(false); }} />
        <Typography.Title level={5}>角色成员</Typography.Title>
        {members.length ? <Listy items={members} rowKey="userId" itemRender={(member) => <Flex justify="space-between" align="center" wrap><Button type="link" onClick={() => void openPerson(member.userId)}>{member.displayName} · {member.userId}</Button><span>{member.inRoster ? member.departments.join('、') : '未在花名册'}</span></Flex>} /> : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="该角色暂无成员" />}
        <Typography.Title level={5}>从花名册搜索人员，加入或转移到当前角色</Typography.Title>
        <Input aria-label="搜索人员" value={query} maxLength={191} placeholder="搜索姓名或userId" onChange={(event) => setQuery(event.target.value)} />
        {query.trim() && (people.length ? <Listy items={people} rowKey="userId" itemRender={(item) => <Flex justify="space-between" align="center" wrap><Button type="link" onClick={() => void openPerson(item.userId)}>{item.displayName} · {item.userId}</Button><span>{item.grant ? `当前角色：${item.grant.role}` : '未授权'}</span></Flex>} /> : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有匹配人员" />)}
      </>}
    </Card></div>}
    {person && meta && <MemberEditor key={person.userId} person={person} selectedRole={selected} meta={meta} onClose={() => setPerson(null)} onSaved={async () => { await loadRoles(); }} />}
  </section>;
}
