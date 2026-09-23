# 基线 spec 核对表

逐条把 16 份 delta spec 的 Requirement 指回可验证的依据。

**依据优先级**：`05-驾驶舱/board/tests/` 的用例 > 代码 > `README.md` > `openspec/references/design/`。

**结论取值**：

| 结论 | 含义 | 处置 |
|---|---|---|
| 已核实 | 指得到具体测试用例或代码位置 | 直接进 `openspec/specs/` |
| 仅文档 | 只有 README 或代码注释支撑，无测试覆盖 | 保留，列入末尾的补测试建议 |
| 不符 | 与代码事实冲突 | 在本 change 内改正 spec 文本（改描述，不改代码） |

依据中 `py:名` 指 `tests/test_<文件>.py` 里的用例名，`js:名` 指 `tests/bridge.test.js` 里的用例名。

---

## 汇总

| 项 | 数 |
|---|---|
| Requirement 总数 | 127 |
| Scenario 总数 | 210 |
| 已核实 | 111 |
| 仅文档 | 16 |
| 不符（已改正，计入已核实） | 4 |

核对过程中另新增 4 条 Requirement（整表导入的范围校验、整表指纹、装载守卫、台账字段值域），
是 spec 漏写而代码有、测试也有的行为，不属于不符。

测试基数：pytest 22 个文件约 340 条用例，`bridge.test.js` 273 条。

## 不符清单（已在 spec 中改正）

| # | capability | 原 spec 写法 | 代码事实 | 依据 |
|---|---|---|---|---|
| 1 | `datasets/import` | 「导入一律按主键增改，服务端按自然主键逐行增改」 | 服务端 `PUT /api/datasets/{name}` 是**整表先删后插**；按主键增改发生在**桥接层**——它把文件合并进内存里的全表再整表推上去 | py:`test_bulk_import_is_refused_to_anyone_who_cannot_see_the_whole_table`（注释原文：「整表导入是『先删后插』」） |
| 2 | `datasets/row-edit` | 「操作日志按可见范围下发，科室主任看本科室的人」 | 日志查看**锁到 Admin / 项目管理员(PMO) 两个角色**，所长、科室主任、项目负责人一律看不到。可见范围裁剪在其之上仍然生效 | py:`test_only_admin_and_pmo_can_view_the_log`、`test_viewing_the_log_is_not_implied_by_seeing_every_project` |
| 3 | `projects/lifecycle` | 删除项目与新建同用「导入/导出底单」权限位 | 删除**另锁 Admin / PMO 角色**；新建不锁角色。理由在用例注释里：编辑/导出那一位 41 人有，其中 28 个是项目负责人 | py:`test_deleting_a_project_is_locked_to_admin_and_pmo`、`test_creating_a_project_is_not_locked_to_admin` |
| 4 | `datasets/import` | 「缺列需二次确认」（前端可放行） | 缺的若是**被角色锁定的列**，服务端直接 403：整表导入先删后插，缺这一列等于把全表该列抹掉，与「改了这一列」同等对待 | py:`test_a_file_missing_the_priority_column_is_treated_as_erasing_it` |

## README 已过时之处（不改 spec，登记备查）

| 位置 | README 写法 | 现状 | 依据 |
|---|---|---|---|
| 「新增与删除项目」 | 入口在数据中心页的「项目主数据管理」一节 | 已并入底单详情页的网格 | js:`项目的新增与删除都在底单详情页里，数据中心不再单挂一节` |
| 「后台重绘」 | 年度目标弹窗的「撤销本条修改」**保留** | 也已摘掉 | js:`年度目标弹窗的「撤销本条修改」也摘掉` |
| 「装载底单」 | 把看板 HTML 自带的内置数据灌进库 | 种子已于 2026-09-18 清空，现在须用快照当模板，脚本会报错并指向 `restore_snapshot.py` | py:`test_says_so_plainly_when_the_template_has_no_seed` |
| 「AI 分析·prompt」 | 数据段限 4000 字符 | 服务端上限 8000 | js:`明细按行截断，prompt 总长不越过服务端 8000 上限` |

---

## 1. `auth/dingtalk-sso`

| Requirement | 依据 | 结论 |
|---|---|---|
| 登录必须解析出企业 userId | `auth/dingtalk_sso.py` 四步调用链；py:`test_dept_scope_resolves_the_department_from_the_directory` | 仅文档 |
| 身份标识集合兜底 | py:`test_round_trip_keeps_all_identifiers`、`test_directory_caches_within_ttl_and_matches_any_identifier` | 已核实 |
| 会话只承载身份，不承载权限结论 | py:`test_round_trip_keeps_all_identifiers`、`test_tampered_payload_is_rejected`、`test_other_secret_cannot_forge_a_session`、`test_expired_session_is_rejected` | 已核实 |
| 本地开发可绕过登录但仅限本地 | `config.py` 的 `BOARD_AUTH_ENABLED`；py:`test_bootstrap_without_session_is_401`（默认开启的反证） | 已核实 |
| 探针接口免登录 | py:`test_health_and_ready_need_no_login` | 已核实 |

## 2. `auth/permissions`

| Requirement | 依据 | 结论 |
|---|---|---|
| 权限来源唯一 | py:`test_reads_the_permission_form_and_splits_each_row_into_people`、`test_unlisted_person_has_no_grant` | 已核实 |
| 一人多行取并集，角色取优先级最高 | py:`test_one_person_in_two_rows_merges_permissions_and_takes_the_higher_role`、`test_admin_keeps_its_own_board_role` | 已核实 |
| 权限位逐字匹配 | py:`test_unknown_role_is_skipped_rather_than_granted`、`test_radio_field_dict_form_is_normalized` | 已核实 |
| 可见范围三档 | py:`test_scope_follows_the_widest_view_permission`、`test_view_all_returns_everything`、`test_dept_scope_matches_department_as_substring`、`test_own_scope_matches_owner_or_team_member` | 已核实 |
| 可见范围算不出来时拒绝而非放行 | py:`test_permission_source_failure_is_503_not_403`、`test_scope_failure_blocks_the_write_instead_of_letting_it_through`、`test_directory_reports_source_failure_instead_of_denying_access` | 已核实 |
| 提供权限自检与授权总览 | py:`test_whoami_with_grant_renders_the_self_check_page`、`test_permission_summary_groups_by_role`、`test_bootstrap_returns_role_and_permission_flags` | 已核实 |

## 3. `auth/field-level-access`

| Requirement | 依据 | 结论 |
|---|---|---|
| 按角色裁剪可写列白名单 | py:`test_admins_and_pmo_can_write_the_priority_columns`、`test_everyone_else_is_refused_with_a_reason_they_can_act_on`、`test_the_column_lock_does_not_spill_onto_ordinary_columns`、`test_new_rows_go_through_the_same_lock` | 已核实 |
| 服务端下发白名单，前端据此置灰 | py:`test_priority_columns_are_only_shipped_to_those_who_may_change_them`；js:`被角色锁掉的列，网格里要说清为什么变灰` | 已核实 |
| 服务端计算出的值不接受手填 | js:`/* 支出列取自月度累计支出底单时置灰 */` 整节（2057 起） | 已核实 |
| 署名类字段锁定为只读 | js:`批示弹窗的批示人预填登录人姓名…且锁成只读`、`反馈弹窗的反馈人同样只读`、`回填历史反馈时保留原来的反馈人` | 已核实 |

## 4. `board/visibility`

| Requirement | 依据 | 结论 |
|---|---|---|
| 隔离必须在服务端完成 | py:`test_datasets_endpoint_applies_the_visible_scope`、`test_the_log_itself_is_withheld_server_side_not_just_hidden` | 已核实 |
| 带项目号的底单按项目裁剪 | py:`test_linked_datasets_follow_the_visible_project_codes`、`test_rows_without_a_project_code_are_kept` | 已核实 |
| 不带项目号的表按语义收口 | py:`test_dept_head_does_not_get_other_departments_headcount`、`test_dept_head_does_not_get_the_whole_roster`、`test_dept_head_budget_is_recomputed_not_org_wide`、`test_view_all_is_untouched` | 已核实 |
| 达成率分母按可见范围重算 | py:`test_dept_head_goal_ratio_is_not_mixed_scope` | 已核实 |
| 汇总数一律现算（含「对所有角色一致」场景） | py:`test_named_budget_is_recomputed_from_the_project_rows`、`test_the_budget_pool_is_kept_because_no_ledger_can_derive_it`、`test_a_project_without_a_budget_does_not_break_the_sum`、`test_plan_count_is_recomputed_for_everyone_not_only_scoped_users`、`test_restrict_org_wide_still_wins_for_scoped_users` | 已核实 |

## 5. `board/payload`

| Requirement | 依据 | 结论 |
|---|---|---|
| 首屏下发数据、行主键与行版本号三件套 | py:`test_board_page_ships_row_versions_next_to_row_keys`、`test_row_keys_for_people_and_depts_follow_the_visible_scope` | 已核实 |
| 下标与主键的换算由主键映射承担 | js:`预载把 row_key 索引的编辑换算成看板用的数组下标`、`issues 的下标编辑换算回 row_key` | 已核实 |
| 页面数据整体来自数据库 | py:`test_root_renders_the_board_with_injected_data`、`test_datasets_endpoint_returns_current_values`；js:`预载清除本地导入覆盖层` | 已核实 |
| 截止月由服务端认定并压过个人状态 | py:`test_default_month_takes_the_latest_month_in_the_monthly_ledger`、`test_default_month_ignores_rows_without_a_month`、`test_default_month_falls_back_to_meta_when_no_monthly_rows`、`test_board_page_ships_the_default_month`；js:`/* 截止月固定为最新，页头下拉撤掉 */` | 已核实 |
| 编辑覆盖层不再随页面下发 | py:`test_payload_no_longer_ships_an_edit_layer_to_the_browser`、`test_residual_overlay_is_still_merged_so_nothing_is_lost` | 已核实 |

## 6. `board/bridge`

| Requirement | 依据 | 结论 |
|---|---|---|
| 看板副本保持未经修改 | py:`test_board_page_injects_the_bridge_before_the_board_script`；js:`要替换的原文必须在 board.html 里真实存在——换一版看板副本就会静默失效` | 已核实 |
| 本地持久化被转发到服务端 | js:`修改一行只提交这一行`、`导入的整表发到底单接口，且不落本地`、`导出走留档接口`、`日志只补发新增条目`；py:`test_edits_need_the_report_permission` 等各写接口权限用例 | 已核实 |
| 加载时以服务端数据覆盖本地残留 | js:`预载把服务端角色写进 state，且不接受本地残留角色`、`预载清除本地导入覆盖层`、`服务端下发的日志原样保留` | 已核实 |
| 权限结论覆盖页面内置判断 | js:`权限函数按宜搭权限位覆盖，而不是按角色名`、`可见范围显示为静态文本而不是下拉选择` | 已核实 |
| 接管脚本的执行顺序是契约 | py:`test_every_bridge_script_is_served`、`test_the_test_harness_loads_exactly_what_the_page_loads` | 已核实 |
| 跨脚本共享的可变状态挂在同一个共享面上 | `bridge-core.js` 的 `window.__PMB__`；无独立用例 | 仅文档 |
| 后台重绘不得打断正在打开的弹窗 | js:`弹窗开着的时候，读缓存回来不重绘`、`弹窗一关就把欠的那次重绘补上`、`没有弹窗时照常重绘` | 已核实 |
| 语义不成立的按钮一律摘除 | js:`「恢复内置数据」按钮对所有人都摘掉，管理员也不例外`、`「撤销本项目修改」按钮被摘掉，「保存」不受影响`、`年度目标弹窗的「撤销本条修改」也摘掉` | 已核实 |

## 7. `board/grid`

| Requirement | 依据 | 结论 |
|---|---|---|
| 行身份以服务端主键为准 | `bridge-grid.js` 第 1 节注释「对不上就别硬配：宁可这张表整张不可编辑」；js:`/* 底单详情页 */` 节（3200 起） | 仅文档 |
| 改动只攒不即时提交 | js:`改一格不会立刻写库，改动先攒着`、`放弃修改会把攒着的改动全扔掉` | 已核实 |
| 提交是整批事务 | `bridge-grid.js` 第 6 节注释「整批是一个事务，一行出错等于一行都没写」；py:`test_a_batch_is_rejected_as_a_whole_if_any_row_is_out_of_scope` | 已核实 |
| 前端校验与服务端值域同构 | `bridge-grid.js` 第 2 节；py:`test_edits_reject_values_that_do_not_fit_the_field`、`test_enum_values_are_checked_per_dataset`、`test_edits_accept_blank_values_so_a_cell_can_be_cleared`、`test_edits_reject_bad_month_format` | 已核实 |
| 列的可选值优先取字段值域 | `bridge-grid.js` 第 3 节「值域锁住了，就照值域给下拉」「现有值不在选项里也得留着」 | 仅文档 |
| 长值列使用多行输入并按换行分隔 | js:`值长的列给 textarea，短的还是单行输入框`、`textarea 里敲的回车：人名当分隔符，多选值直接去掉` | 已核实 |
| 被角色锁定的列给出说明 | js:`被角色锁掉的列，网格里要说清为什么变灰` | 已核实 |
| 行增删按底单类型分流 | js:`项目的新增与删除都在底单详情页里`、`没有「编辑/导出」权限，网格里不出现项目的新增与删除`；py:`test_only_hand_created_datasets_can_be_deleted` | 已核实 |
| 保存后整体刷新数据 | `bridge-grid.js` 第 6 节「整份数据重新拉一遍再画」 | 仅文档 |
| 操作日志记录字段级改动 | js:`日志详情记到字段级：哪个字段从什么改成了什么`、`空值在日志里写「空」`、`长文本只截显示，比对走原值`、`顿号列表按整串比` | 已核实 |

> 冻结列（js:`前两列冻结：横着拉到最右边也知道这一行是谁的`）在 spec 中未立条目——属纯显示层，不构成对外行为契约，不补。

## 8. `datasets/registry`

| Requirement | 依据 | 结论 |
|---|---|---|
| 底单注册表是唯一定义源 | py:`test_km_datasets_are_not_registered_as_board_datasets`、`test_board_payload_only_reads_the_twelve_ledgers`（断言实为全部 `DATASET_NAMES`，用例名已过时） | 已核实 |
| 行主键由自然主键列生成 | py:`test_row_key_is_code_and_seq_not_row_order`、`test_same_project_different_seq_are_different_rows`、`test_inserting_a_node_does_not_move_the_others`、`test_new_project_row_uses_its_natural_key`、`test_new_row_gets_a_generated_key` | 已核实 |
| 写入字段白名单 | py:`test_unknown_fields_are_rejected`（state_routes 与 projects 各一）、`test_edits_reject_unknown_or_non_editable_datasets` | 已核实 |
| 字段值域按类型校验 | py:`test_edits_reject_values_that_do_not_fit_the_field`、`test_seq_only_takes_positive_integers`、`test_planned_dates_must_be_real_dates`、`test_budget_and_spend_take_numbers_only`、`test_st_and_en_rules_do_not_leak_to_other_datasets` | 已核实 |
| 主键列与引用列的写入语义不同 | py:`test_the_natural_key_cannot_be_edited`、`test_primary_key_fields_are_not_writable`、`test_an_issue_cannot_be_pinned_to_an_invisible_project`、`test_composite_key_datasets_still_check_which_project_you_hang_it_on` | 已核实 |
| 按项目隔离的底单需显式登记 | py:`test_unscoped_datasets_are_not_filtered`、`test_tables_that_are_not_scoped_by_project_are_unaffected` | 已核实 |

## 9. `datasets/row-edit`

| Requirement | 依据 | 结论 |
|---|---|---|
| 一行只有一个当前值 | py:`test_datasets_endpoint_returns_current_values`、`test_residual_overlay_is_still_merged_so_nothing_is_lost`、`test_full_import_clears_the_edit_overlay_for_that_dataset` | 已核实 |
| 编辑按行增量提交 | py:`test_edits_are_written_per_row_with_the_session_actor`；js:`修改一行只提交这一行，不整表覆盖`、`连续两次编辑不同的行，第二次不会重发第一次的内容` | 已核实 |
| 行版本号拦截过期覆盖 | `db/engine.py:748` `apply_row_edits` 抛 `RowVersionConflict`；py:`test_delete_reports_a_version_conflict`；js:`/* 并发：行版本号 */` 节（2002 起） | 已核实 |
| 每次改动留痕 | `board_row_history` 写入；无独立用例 | 仅文档 |
| 写入需通过三道校验 | py:`test_cannot_edit_a_row_outside_your_scope`、`test_a_batch_is_rejected_as_a_whole_if_any_row_is_out_of_scope`、`test_unknown_fields_are_rejected`、`test_an_issue_cannot_be_pinned_to_an_invisible_project`、`test_scope_failure_blocks_the_write_instead_of_letting_it_through` | 已核实 |
| 软删除只对人工建出的行开放 | py:`test_only_hand_created_datasets_can_be_deleted`、`test_delete_marks_the_row_and_keeps_it`、`test_delete_is_scope_checked`、`test_duplicate_key_says_so_instead_of_asking_you_to_retry` | 已核实 |
| 批示只允许追加与回填 | py:`test_directives_cannot_be_wiped_by_one_put`、`test_directives_can_still_be_added_and_answered`、`test_directives_need_the_direct_permission` | 已核实 |
| 操作日志的查看锁定到管理角色 **（不符 #2，已改）** | py:`test_only_admin_and_pmo_can_view_the_log`、`test_the_role_list_holds_board_role_names_not_yida_ones`、`test_viewing_the_log_is_not_implied_by_seeing_every_project` | 已核实（改后） |
| 操作日志在可查看的前提下仍按可见范围裁剪 | py:`test_log_scope_all_sees_everyone`、`test_log_scope_dept_head_sees_their_department`、`test_log_scope_owner_sees_only_themselves`、`test_log_actor_comes_from_the_session_not_the_client` | 已核实 |

## 10. `datasets/import`

| Requirement | 依据 | 结论 |
|---|---|---|
| 服务端整表导入是先删后插 **（不符 #1，已改）** | py:`test_bulk_import_is_refused_to_anyone_who_cannot_see_the_whole_table`、`test_dataset_import_dedupes_repeated_keys` | 已核实（改后） |
| 整表导入要求能看全表 **（新增）** | py:`test_bulk_import_is_refused_to_anyone_who_cannot_see_the_whole_table`、`test_bulk_import_still_works_for_someone_who_sees_everything`、`test_tables_that_are_not_scoped_by_project_are_unaffected` | 已核实 |
| 整表导入带指纹做并发控制 **（新增）** | py:`test_import_passes_the_caller_token_down_to_the_engine`、`test_import_conflict_is_409_and_says_what_to_do`、`test_import_returns_the_new_token_so_a_second_import_does_not_self_conflict`、`test_fingerprint_notices_every_kind_of_write`、`test_the_check_happens_inside_the_lock_not_before_it`；js:`整表导入带上读到这张表时的指纹` | 已核实 |
| 桥接层按主键合并后再整表推送 | js:`/* 一次导入只能推一次 */` 节（2316 起）、`导入的整表发到底单接口，且不落本地` | 已核实 |
| 空值不覆盖已有值 | py:`test_blank_and_null_are_the_same_value_after_a_csv_round_trip` | 已核实 |
| 导入前判定文件更像哪张底单 | js:`/* 导入前校验：底单类型选错就挡下来 */` 节（2130 起）、`/* 读不出表头时要说清原因 */` 节（2255 起） | 已核实 |
| 缺列需二次确认；缺的若是锁定列则服务端 403 **（不符 #4，已改）** | py:`test_a_file_missing_the_priority_column_is_treated_as_erasing_it`、`test_bulk_import_cannot_smuggle_a_priority_change_past_the_lock` | 已核实（改后） |
| 整表导入清除该底单的编辑覆盖层 | py:`test_full_import_clears_the_edit_overlay_for_that_dataset` | 已核实 |
| 整表导入前自动存快照 | py:`test_import_snapshots_the_previous_rows_first`、`test_import_is_cancelled_when_the_snapshot_cannot_be_saved`、`test_repeated_import_of_the_same_data_stores_one_snapshot`、`test_snapshot_is_stored_again_once_the_data_changes` | 已核实 |
| 支持 xlsx 输入 | py:`test_xlsx_comes_back_as_csv_for_the_existing_import_pipeline`、`test_rows_are_padded_to_the_widest_row_not_trimmed_per_row`、`test_hundreds_of_trailing_blank_rows_do_not_become_data`、`test_a_file_that_is_not_a_spreadsheet_says_so_and_points_at_dlp` | 已核实 |
| 源表脏数据在导入时分流 | py:`test_text_ranks_keep_the_original_instead_of_guessing_a_number`、`test_dates_and_words_go_to_different_fields`、`test_fractions_become_percentages`、`test_a_value_above_one_is_not_multiplied`、`test_slash_means_empty_not_a_value`、`test_recognises_the_shapes_excel_actually_writes` | 已核实 |
| 上游代码按共用别名表归一 | py:`test_the_alias_table_maps_onto_projects_that_really_exist`、`test_the_shared_alias_table_is_what_maps_these_codes`、`test_a_code_that_itself_contains_a_slash_is_matched_whole_first`、`test_an_unknown_code_is_reported_not_guessed` | 已核实 |

## 11. `datasets/rollback`

| Requirement | 依据 | 结论 |
|---|---|---|
| 快照可检索且能与导入配对 | py:`test_import_snapshots_the_previous_rows_first`（写入侧）；`restore_snapshot.py --list` 无用例 | 仅文档 |
| 回滚默认预检不写库 | `restore_snapshot.py` 无测试文件 | 仅文档 |
| 回滚前先存当前数据的快照 | 同上 | 仅文档 |
| 回滚后回读核对行数 | 同上 | 仅文档 |
| 装载是幂等的且默认预检 | py:`test_lets_a_full_template_through`、`test_empty_table_is_fine_when_the_live_table_is_also_empty` | 已核实 |
| 装载前比对源与库，源为空而库有行则整体中止 **（新增）** | py:`test_refuses_to_wipe_a_table_that_has_rows`、`test_refuses_a_server_rendered_page_that_only_holds_one_persons_scope`、`test_says_so_plainly_when_the_template_has_no_seed` | 已核实 |
| 页面不提供清空本地数据的恢复入口 | js:`「恢复内置数据」按钮对所有人都摘掉，管理员也不例外`、`/* 「恢复内置数据」必须有弹窗 */` 节（2574 起） | 已核实 |

## 12. `projects/lifecycle`

| Requirement | 依据 | 结论 |
|---|---|---|
| 新建项目单开接口并要求更高的权限位 | py:`test_creating_a_project_needs_the_edit_permission`、`test_creating_a_project_is_not_locked_to_admin`、`test_project_endpoints_require_login` | 已核实 |
| 删除项目另锁 Admin / PMO 角色 **（不符 #3，已改）** | py:`test_deleting_a_project_is_locked_to_admin_and_pmo`、`test_deleting_a_project_needs_the_edit_permission` | 已核实（改后） |
| 新项目必须落在自己的可见范围内 | py:`test_a_department_head_cannot_create_a_project_for_another_department`、`test_a_department_head_can_create_within_their_own_department`、`test_creating_a_project_is_not_blocked_by_its_own_invisibility` | 已核实 |
| 新建只收必要字段 | py:`test_required_fields_are_enforced`、`test_unknown_fields_are_rejected_not_dropped`、`test_a_duplicate_code_is_reported_as_such_not_as_try_again_later`、`test_bad_input_is_a_422_with_the_reason`、`test_values_are_trimmed` | 已核实 |
| 项目代码以查询参数传递 | py:`test_codes_with_slashes_and_spaces_are_allowed`、`test_bad_codes_are_rejected`、`test_a_missing_code_is_rejected` | 已核实 |
| 删除前提供只读预演 | py:`test_impact_lists_what_goes_and_what_stays`、`test_impact_does_not_touch_anything`、`test_impact_is_scope_checked_too` | 已核实 |
| 删除是级联软删 | py:`test_deviation_rows_die_with_their_project`、`test_you_cannot_delete_a_project_you_cannot_see` | 已核实 |
| 财务底单不随项目删除 | py:`test_impact_lists_what_goes_and_what_stays`（「保留不动」一侧） | 已核实 |
| 拆分子代码的认领要减去其它在管项目 | py:`test_a_split_project_claims_its_sub_codes`、`test_a_sub_code_that_is_itself_a_live_project_is_not_claimed`、`test_the_real_mt002_pair_stays_separate`、`test_deleting_mt002_pair_does_not_claim_the_standalone_project`、`test_the_visible_scope_is_computed_from_all_projects_not_just_visible_ones` | 已核实 |
| 删过的项目代码可以重建 | `engine.create_dataset_row()` 的复活路径；唯一键不看 `deleted_at`。无独立用例 | 仅文档 |
| 项目增删后重算支出归属 | py:`test_creating_a_project_recomputes_spend`、`test_deleting_recomputes_spend` | 已核实 |

## 13. `projects/derived-fields`

| Requirement | 依据 | 结论 |
|---|---|---|
| 派生列跟随项目主数据 | py:`test_stale_owner_is_brought_in_line`、`test_a_project_renamed_afterwards_shows_the_new_name_everywhere`、`test_a_subtype_filled_in_later_reaches_the_derived_ledgers`、`test_only_the_three_derived_ledgers_are_in_scope`、`test_dept_is_never_touched`、`test_a_blank_value_in_the_master_never_overwrites`；js:`/* 派生列不止负责人 */` 节（4597 起） | 已核实 |
| 派生列对齐默认只体检不写库 | py:`test_rows_already_in_line_are_left_alone`、`test_rows_whose_project_is_not_visible_are_left_alone` | 已核实 |
| 规则只有一份并下发给前端 | py:`test_the_rule_lives_in_one_place_and_is_shipped_to_the_front_end`、`test_the_derived_field_rule_is_shipped_so_the_front_end_has_no_second_copy` | 已核实 |
| 上游代码按共用别名表归一 | 见 §10 同名条目 | 已核实 |
| 月度投入按月存当月数，支出由服务端加和 | py:`test_year_spend_sums_the_months_of_that_year`、`test_previous_year_counts_into_the_running_total_but_not_this_year`、`test_missing_opening_balance_counts_as_zero`、`test_project_without_budget_keeps_its_rate`、`test_rows_without_an_amount_are_skipped`、`test_monthly_import_writes_the_recomputed_spend_into_projects`、`test_importing_another_ledger_does_not_touch_project_spend` | 已核实 |
| 加和必须在服务端按全量数据计算 | py:`test_monthly_import_writes_the_recomputed_spend_into_projects`；`data/spend.py` 不接受范围参数 | 已核实 |
| 合并代码的支出要摊得到 | py:`test_merged_project_code_takes_both_cost_codes` | 已核实 |
| 挂不上项目的支出必须被统计并上报 | py:`test_codes_with_no_project_are_reported`、`test_projects_without_any_month_are_reported` | 已核实 |
| 派生支出列在有来源时不可手填 | js:`/* 支出列取自月度累计支出底单时置灰 */` 节（2057 起） | 已核实 |
| 用于展示的派生指标现算 | js:`/* AI 提示词里的完成率必须现算 */` 节（3002 起） | 已核实 |

## 14. `projects/priority`

| Requirement | 依据 | 结论 |
|---|---|---|
| 优先度以五列落在项目主数据 | py:`test_text_ranks_keep_the_original_instead_of_guessing_a_number`、`test_a_rank_with_a_note_is_not_silently_truncated_to_a_number` | 已核实 |
| 优先度只对特定角色可写 | 见 §3 首条 | 已核实 |
| 多页支持按优先度排序 | js:`/* 项目优先度：排序与两个筛选 */` 节（3843 起）、`/* 明细表默认按优先度升序 */` 节（4654 起）、`/* 甘特按优先度排 */` 节（4285 起） | 已核实 |
| 支持按优先度相关维度筛选 | js:`/* 项目进度：按项目类型（大类/子类）筛 */` 节（4526 起）、`/* 下钻列表：优先度列 + desc 转发 */` 节（4686 起） | 已核实 |
| 优先度导入可重复执行 | py:`test_diff_only_reports_rows_whose_values_really_change`、`test_a_project_with_no_priority_yet_counts_as_a_change`、`test_two_source_rows_hitting_one_merged_project_keep_the_better_rank`、`test_unmatched_source_rows_are_collected_not_dropped`、`test_a_row_covering_two_projects_lands_on_both`、`test_sheet_names_are_matched_by_keyword_not_by_full_name`、`test_sheets_that_are_not_one_of_the_four_are_skipped` | 已核实 |

## 15. `km-ledger`

| Requirement | 依据 | 结论 |
|---|---|---|
| 台账与看板底单分开注册 | py:`test_km_datasets_are_not_registered_as_board_datasets`、`test_board_payload_only_reads_the_twelve_ledgers` | 已核实 |
| 台账按项目按需拉取 | py:`test_rows_require_a_project_code`、`test_unknown_module_is_404` | 已核实 |
| 表结构由字段定义生成 | py:`test_every_module_declares_fields`、`test_no_module_declares_an_attachment_column`；`ensure_km_schema()` 的建表与补列本身无用例 | 仅文档 |
| 台账行直接写入，逐次留痕 | py:`test_create_writes_the_row`、`test_update_merges_onto_the_stored_row` | 已核实 |
| 台账读写的权限与可见范围 | py:`test_meta_needs_a_grant`、`test_own_scope_only_sees_own_projects`、`test_dept_scope_can_read_a_split_child_code`、`test_own_scope_cannot_read_another_departments_split_child`、`test_reading_an_invisible_project_is_indistinguishable_from_a_missing_one`、`test_create_needs_the_report_permission`、`test_create_rejects_a_project_outside_the_scope`、`test_update_cannot_move_a_row_to_an_invisible_project`、`test_delete_needs_the_report_permission`、`test_delete_refuses_a_row_outside_the_scope` | 已核实 |
| 提供台账字段定义接口 | py:`test_meta_lists_all_fourteen_modules_all_open_for_filling`、`test_every_project_shows_its_master_data_name`、`test_meta_splits_the_merged_project_into_two`、`test_split_children_point_back_at_the_master_row` | 已核实 |
| 台账字段值域校验 **（新增）** | py:`test_unknown_fields_are_rejected`、`test_required_fields_are_enforced_on_every_module`、`test_bad_date_format_is_rejected`、`test_the_bottleneck_deadline_is_a_date_not_a_month`、`test_enum_values_are_checked`、`test_chain_step_dates_are_validated`、`test_an_old_integer_chain_is_upgraded_in_place` | 已核实 |
| 到期预警在页头呈现 | py:`test_alerts_are_limited_to_the_visible_scope`、`test_alerts_carry_badge_counts`、`test_alerts_need_a_grant`、`test_expired_anchor_is_critical`、`test_anchor_within_a_month_is_a_warning`、`test_anchor_beyond_a_month_is_quiet`、`test_missing_anchor_is_reported_as_info_not_silence`、`test_a_finished_row_stops_alerting`、`test_a_stalled_chain_names_the_next_step` | 已核实 |
| 台账页签不改动看板页面源码 | `static/km.js` 包 `render`；无独立用例 | 仅文档 |
| 台账随项目删除级联软删 | py:`test_deviation_rows_die_with_their_project`（同一级联路径）；台账侧无独立用例 | 仅文档 |

## 16. `ai/insight`

| Requirement | 依据 | 结论 |
|---|---|---|
| 模型调用一律经由服务端 | py:`test_unconfigured_ai_reports_503_not_a_model_error`；js:`AI 配置不再从本地读取，也不再随看板写回服务端`；py:`test_ai_config_is_no_longer_writable_from_the_board` | 已核实 |
| AI 通路只读且不需要额外权限位 | py:`test_analyze_needs_a_view_permission`、`test_chat_needs_a_view_permission`、`test_analyze_requires_login`、`test_chat_requires_login` | 已核实 |
| 分析面板渲染绝不调用模型 | js:`渲染只读缓存，绝不触发分析——切页面也算渲染`、`拿到结论后面板渲染 AI 正文，之后怎么切都不再调模型`、`只有点「重新分析」才调模型，且要求服务端跳过缓存`、`这一页还没有结论时用规则引擎兜底` | 已核实 |
| 分析结论缓存键为有限集合且由服务端认定 | py:`test_each_page_and_month_caches_separately`、`test_visible_scope_comes_from_the_server_not_the_request`、`test_data_changes_do_not_invalidate_the_cache`、`test_same_prompt_hits_the_cache_and_skips_the_model`、`test_refresh_bypasses_the_cache`、`test_reanalyze_overwrites_the_cached_conclusion`；js:`读缓存用的页签与截止月，和写缓存是同一把钥匙`、`换截止月要重读缓存` | 已核实 |
| 分析结论标注生成时间 | js:`刚算出来的结论也标上分析时间` | 已核实 |
| 模型输入与用户所见同源 | js:`prompt 带上本页规则引擎要点`、`六个页签的 prompt 各不相同`、`明细走看板的可见范围函数，不把越权项目塞进 prompt`、`明细按行截断，prompt 总长不越过服务端 8000 上限`、`拿不到本页要点时退回看板原来那版 prompt` | 已核实 |
| 对话的身份与规则由服务端提供 | py:`test_chat_system_prompt_comes_from_the_server_not_the_request`、`test_chat_tells_the_model_who_is_asking_and_what_they_can_see` | 已核实 |
| 对话输入有明确上限 | py:`test_chat_rejects_oversized_input`、`test_overlong_prompt_is_rejected`、`test_empty_prompt_is_rejected` | 已核实 |
| 对话以流式返回并处理中断 | py:`test_chat_streams_the_answer_in_pieces`、`test_chat_reports_a_mid_stream_failure_as_an_event`、`test_chat_keeps_what_was_already_said_when_the_stream_breaks`；js:`流中途报错时把已生成的部分留住，并说明没答完`、`多轮对话把上一轮带上，但半截的回答不进历史` | 已核实 |
| 回答渲染不得注入 HTML | js:`流式回答逐块渲染，markdown 拼成 DOM 而不是塞 innerHTML`、`回答里的尖括号当文字渲染，不会变成标签`、`缓存里的结论按看板同一口径转义并保留换行` | 已核实 |
| 逐次记录真实的模型调用 | py:`test_analyze_records_the_call_in_the_ledger`、`test_cache_hits_are_not_recorded_in_the_ledger`、`test_the_ledger_row_exists_before_the_first_token`、`test_chat_records_the_question_and_the_full_answer`、`test_chat_records_the_system_prompt_it_actually_sent`、`test_a_failed_analysis_is_recorded_with_its_error_code` | 已核实 |
| 流结束以终止标记为准 | py:`test_chat_treats_an_empty_answer_as_a_failure`（相邻但不等价）；`[DONE]` 与 `stream_broken` 的判定本身无用例 | 仅文档 |
| 台账写入失败不影响本次调用 | py:`test_a_broken_ledger_does_not_break_the_answer` | 已核实 |
| 调用台账按底单密级管理 | 组织约定，非代码行为 | 仅文档 |

---

## 建议补测试清单（不在本 change 内实施）

按「出问题最难发现」排序。

| # | 缺口 | 为什么值得补 |
|---|---|---|
| 1 | `restore_snapshot.py` 整个脚本无测试 | 它是误导入之后唯一的退路，四条行为（预检不写库、回滚前自建快照、回读核对、按 id 选快照）全靠人工。这条路径出错时，正在用它的人已经处在一次事故里 |
| 2 | 软删项目代码重建的复活路径无测试 | 唯一键不看 `deleted_at`，撞到软删行要走复活分支。写错就是「删过的代码永久不可用」，而用户只看到「新增失败，请稍后重试」 |
| 3 | `ensure_km_schema()` 的建表与自动补列无测试 | 加字段只改字段定义、不写 DDL 是这套设计的前提。补列失败会在启动时才暴露，且只影响新字段 |
| 4 | AI 流式的 `[DONE]` 终止判定无测试 | 连接被掐断时循环也会正常走完。判定写错就是「半截答案记成成功」，台账上看不出来 |
| 5 | `board_row_history` 留痕的完整性无测试 | 它是所有误改的唯一倒查依据；不写或写漏不会让任何主流程失败 |
| 6 | 台账随项目删除的级联软删无独立用例 | 现有用例只覆盖 `deviation`。14 张台账走的是另一条按 `project_code` 的路径 |
| 7 | `km.js` 包 `render` 的接管无用例 | 只往导航里加页签而不包 `render` 会直接抛异常；换新版看板副本时最容易漏 |
| 8 | `bridge-grid.js` 行主键对不齐时整张只读的兜底无用例 | 兜底不生效就会「改的是 A 行，写进去的是 B 行」 |
