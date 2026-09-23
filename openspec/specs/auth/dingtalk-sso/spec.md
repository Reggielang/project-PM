# auth/dingtalk-sso Specification

## Purpose

把钉钉工作台里的登录人解析成企业内唯一的身份，并用一枚签名会话承载它，使后续所有请求都能在不信任前端参数的前提下认定「你是谁」。

## Requirements

### Requirement: 登录必须解析出企业 userId

系统 SHALL 把钉钉免登返回的授权码解析为**企业 userId**，而不是停留在 unionId 或 openId。钉钉用户信息接口返回的 unionId/openId 与权限配置表中存储的企业 userId 不属于同一命名空间，未完成该映射的身份 MUST NOT 被当作已识别用户。

#### Scenario: 授权码换到企业 userId
- **WHEN** 用户从钉钉工作台进入看板，回调带回有效授权码
- **THEN** 系统完成「授权码 → 用户信息 → unionId → 企业 userId」的解析，并以该企业 userId 作为身份主键

#### Scenario: 映射失败时不降级放行
- **WHEN** unionId 到企业 userId 的映射未能返回结果
- **THEN** 系统 MUST NOT 使用 unionId 或 openId 冒充企业 userId 继续授权，而是判定为未识别身份

### Requirement: 身份标识集合兜底

系统 SHALL 在身份对象上同时保留企业 userId、unionId 与 openId 三个标识；权限匹配时按集合求交，任一命中即视为匹配。

#### Scenario: 权限表用非主标识登记
- **WHEN** 权限配置中某人的标识与企业 userId 不一致，但与其 unionId 一致
- **THEN** 该人的权限仍被正确匹配到

### Requirement: 会话只承载身份，不承载权限结论

会话凭证 SHALL 经签名后下发，且只存放身份信息。权限位、角色与可见范围 MUST 在每次请求时重新解析，不得从会话中读取。

#### Scenario: 权限配置变更后立即生效
- **WHEN** 管理员在权限配置表中调整了某人的权限位，该人的会话尚未过期
- **THEN** 其下一次请求即按新的权限位判定，无需重新登录

#### Scenario: 篡改会话被拒
- **WHEN** 请求携带被修改过的会话凭证
- **THEN** 系统拒绝该会话并视为未登录

### Requirement: 本地开发可绕过登录但仅限本地

系统 SHALL 提供关闭鉴权的开发模式，以全权限的固定身份运行。该模式 MUST 通过显式配置开启，且 MUST NOT 是默认值。

#### Scenario: 默认配置下鉴权开启
- **WHEN** 未设置鉴权开关
- **THEN** 系统按开启鉴权运行，未登录访问返回登录壳页

### Requirement: 探针接口免登录

健康与就绪探针 SHALL 在未登录状态下可访问，且不泄露任何业务数据。

#### Scenario: 容器编排探测
- **WHEN** 编排系统匿名请求健康或就绪探针
- **THEN** 返回状态结果，不要求会话
