# Spec Delta

## MODIFIED Requirements

### Requirement: 登录必须解析出企业 userId

系统 SHALL 把钉钉免登返回的授权码解析为**企业 userId**，而不是停留在 unionId 或 openId。MySQL 驾驶舱授权以企业 userId 为唯一身份键；未完成该映射的身份 MUST NOT 被当作已识别用户。

#### Scenario: 授权码换到企业 userId
- **WHEN** 用户从钉钉工作台进入看板，回调带回有效授权码
- **THEN** 系统完成「授权码 → 用户信息 → unionId → 企业 userId」的解析，并以该企业 userId 作为身份主键

#### Scenario: 映射失败时不降级放行
- **WHEN** unionId 到企业 userId 的映射未能返回结果
- **THEN** 系统 MUST NOT 使用 unionId 或 openId 冒充企业 userId 继续授权，而是判定为未识别身份

### Requirement: 身份标识集合兜底

系统 SHALL 在身份对象上保留钉钉返回的企业 userId、unionId 与 openId 供身份追踪，但驾驶舱授权 SHALL 只按企业 userId 匹配。其他标识即使与某条授权的 userId 文本相同，MUST NOT 因此取得该授权。

#### Scenario: 权限表用非主标识登记
- **WHEN** 登录人的 unionId 与另一条授权记录的企业 userId 文本相同
- **THEN** 系统不把另一人的授权匹配给该登录人

### Requirement: 会话只承载身份，不承载权限结论

会话凭证 SHALL 经签名后下发，且只存放身份信息。权限位、角色、可见范围与业务页面 MUST 在每次请求时从当前 MySQL 授权重新解析，不得从会话中读取。

#### Scenario: 权限配置变更后立即生效
- **WHEN** Admin 在权限管理页调整某人的授权并保存，该人的会话尚未过期
- **THEN** 其下一次请求即按新授权判定，无需重新登录

#### Scenario: 篡改会话被拒
- **WHEN** 请求携带被修改过的会话凭证
- **THEN** 系统拒绝该会话并视为未登录
