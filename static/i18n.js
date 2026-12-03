'use strict';

/* 多语言 + 主题偏好：首次按浏览器语言 / 系统配色设定，之后记忆用户选择 */
const I18N_ROWS = [
  // key, 简体中文, 繁體中文, English
  ['app.name', 'Domain Manager', 'Domain Manager', 'Domain Manager'],
  ['app.subtitle', '域名资产台', '網域資產台', 'Domain Asset Console'],
  ['app.console', 'DOMAIN ASSET CONSOLE', 'DOMAIN ASSET CONSOLE', 'DOMAIN ASSET CONSOLE'],
  ['app.today', 'TODAY', 'TODAY', 'TODAY'],
  ['app.domainEyebrow', 'DOMAIN', 'DOMAIN', 'DOMAIN'],
  ['app.private', 'PRIVATE ACCESS', 'PRIVATE ACCESS', 'PRIVATE ACCESS'],

  ['nav.dashboard', '总览', '總覽', 'Overview'],
  ['nav.domains', '域名列表', '網域列表', 'Domains'],
  ['nav.history', '变更历史', '變更歷史', 'Change History'],
  ['nav.import', '导入 / 导出', '匯入 / 匯出', 'Import / Export'],
  ['nav.settings', '设置', '設定', 'Settings'],
  ['nav.logs', '日志', '日誌', 'Logs'],
  ['nav.collapse', '收起菜单', '收起選單', 'Collapse menu'],
  ['nav.logout', '退出登录', '登出', 'Sign out'],
  ['nav.expand', '展开菜单', '展開選單', 'Expand menu'],

  ['top.refresh', '刷新', '重新整理', 'Refresh'],
  ['top.checkAll', '全部检查', '全部檢查', 'Check all'],
  ['top.addDomain', '添加域名', '新增網域', 'Add domain'],

  ['title.dashboard', '总览', '總覽', 'Overview'],
  ['sub.dashboard', '到期、续费、平台归属一目了然', '到期、續費、平台歸屬一目瞭然', 'Expiry, renewal and platform at a glance'],
  ['title.domains', '域名列表', '網域列表', 'Domains'],
  ['sub.domains', '分组、价格状态与生命周期集中管理', '分組、價格狀態與生命週期集中管理', 'Groups, pricing and lifecycle in one place'],
  ['title.history', '变更历史', '變更歷史', 'Change History'],
  ['sub.history', '追踪域名关键字段的变化与快照时间线', '追蹤網域關鍵欄位的變化與快照時間軸', 'Track field changes and snapshot timeline'],
  ['title.import', '导入 / 导出', '匯入 / 匯出', 'Import / Export'],
  ['sub.import', 'CSV 导入与导出，或连接注册商 API 同步域名', 'CSV 匯入與匯出，或連接註冊商 API 同步網域', 'CSV import and export, or sync via registrar API'],
  ['title.settings', '设置', '設定', 'Settings'],
  ['sub.settings', '提醒规则、通知渠道与数据采集', '提醒規則、通知頻道與資料採集', 'Reminders, notifications and data collection'],
  ['title.logs', '日志', '日誌', 'Logs'],
  ['sub.logs', '通知发送记录与采集检查记录', '通知傳送記錄與採集檢查記錄', 'Notification and check records'],

  ['auth.login', '登录', '登入', 'Sign in'],
  ['auth.setup', '设置访问密码', '設定訪問密碼', 'Set access password'],
  ['auth.descLogin', '请输入访问密码以查看域名资产。', '請輸入訪問密碼以查看網域資產。', 'Enter your password to view your domains.'],
  ['auth.descSetup', '首次使用，请设置密码保护你的域名资产。', '首次使用，請設定密碼保護你的網域資產。', 'Set a password to protect your domain assets.'],
  ['auth.dataError', '数据目录权限异常，请查看容器日志并修复 data/ 权限后再初始化。', '資料目錄權限異常，請查看容器日誌並修復 data/ 權限後再初始化。', 'Data directory permission error. Check container logs and fix data/ permissions before setup.'],
  ['auth.password', '访问密码', '訪問密碼', 'Access password'],
  ['auth.confirm', '确认密码', '確認密碼', 'Confirm password'],
  ['auth.token', '首设令牌（见容器启动日志）', '首設令牌（見容器啟動日誌）', 'Setup token (see container logs)'],
  ['auth.submitLogin', '登录', '登入', 'Sign in'],
  ['auth.submitSetup', '设置并进入', '設定並進入', 'Set and enter'],
  ['auth.mismatch', '两次输入的密码不一致', '兩次輸入的密碼不一致', 'Passwords do not match'],
  ['auth.retryMin', '{n} 分钟后重试', '{n} 分鐘後重試', 'Retry in {n} min'],
  ['auth.remaining', '剩余 {n} 次机会', '剩餘 {n} 次機會', '{n} attempts remaining'],
  ['auth.expired', '会话已过期，请重新登录', '工作階段已過期，請重新登入', 'Session expired, please sign in again'],
  ['auth.passkeyLogin', '使用 Passkey 登录', '使用 Passkey 登入', 'Sign in with Passkey'],

  ['dash.hero', '域名资产总览', '網域資產總覽', 'Domain asset overview'],
  ['dash.heroContext', '默认提醒 {days} 天 · {n} 个域名单独设置', '預設提醒 {days} 天 · {n} 個網域單獨設定', 'Default reminders: {days} days · {n} domains customized'],
  ['dash.notChecked', '尚未检查', '尚未檢查', 'Not checked yet'],
  ['dash.lastCheck', '最近检查', '最近檢查', 'Last check'],
  ['dash.upcoming', '即将到期', '即將到期', 'Expiring soon'],
  ['dash.upcomingDesc', '按剩余天数排序', '依剩餘天數排序', 'Sorted by days left'],
  ['dash.top10', 'TOP 10', 'TOP 10', 'TOP 10'],
  ['dash.byGroup', '分组分布', '分組分佈', 'By group'],
  ['dash.byGroupDesc', '个人 / 工作 / 自定义', '個人 / 工作 / 自訂', 'Personal / Work / Custom'],
  ['dash.byRegistrar', '注册商分布', '註冊商分佈', 'By registrar'],
  ['dash.byRegistrarDesc', '域名数量与年成本', '網域數量與年成本', 'Count and annual cost'],
  ['dash.recentNotify', '最近通知', '最近通知', 'Recent notifications'],
  ['dash.recentNotifyDesc', '发送成功与失败的记录', '傳送成功與失敗的記錄', 'Sent and failed records'],
  ['dash.recentChanges', '最近异动', '最近異動', 'Recent changes'],
  ['dash.recentChangesDesc', '检测到的关键字段变更', '偵測到的關鍵欄位變更', 'Detected key field changes'],
  ['stat.total', '域名总数', '網域總數', 'Total domains'],
  ['stat.expiring', '即将到期', '即將到期', 'Expiring soon'],
  ['stat.expired', '已过期', '已過期', 'Expired'],
  ['stat.ssl', 'SSL 告警', 'SSL 告警', 'SSL alerts'],
  ['stat.cost', '年度续费成本', '年度續費成本', 'Annual renewal cost'],
  ['stat.unknown', '日期待补全', '日期待補全', 'Dates missing'],
  ['stat.totalHint', '全部资产', '全部資產', 'All assets'],
  ['stat.expiringHint', '提醒窗口内到期', '提醒視窗內到期', 'Within reminder window'],
  ['stat.expiredHint', '需要立即处理', '需要立即處理', 'Needs immediate action'],
  ['stat.sslHint', '证书即将到期', '憑證即將到期', 'Certificates expiring'],
  ['stat.costHint', '按台账价格汇总', '依台帳價格彙總', 'Summed from ledger'],
  ['stat.unknownHint', '免费平台 / 子域常见', '免費平台 / 子網域常見', 'Common for free/sub domains'],

  ['unit.count', '{n} 个', '{n} 個', '{n}'],
  ['unit.cost', '· {n}', '· {n}', '· {n}'],
  ['unfilled', '未填写', '未填寫', 'Unfilled'],
  ['noPlatform', '未填托管', '未填託管', 'No host'],
  ['empty.upcoming', '还没有带到期日期的域名', '還沒有到期日期的網域', 'No domains with an expiry date yet'],
  ['empty.notify', '还没有通知记录', '還沒有通知記錄', 'No notifications yet'],
  ['empty.check', '暂无检查记录', '暫無檢查記錄', 'No check records yet'],
  ['empty.change', '暂无异动记录，域名关键字段保持稳定', '暫無異動記錄，網域關鍵欄位保持穩定', 'No changes yet, key fields are stable'],
  ['empty.group', '暂无数据，添加域名后会自动统计。', '暫無資料，新增網域後會自動統計。', 'No data yet, add domains to see stats.'],
  ['empty.snapshots', '该域名还没有快照记录', '該網域還沒有快照記錄', 'No snapshots for this domain yet'],

  ['th.domain', '域名', '網域', 'Domain'],
  ['th.group', '分组', '分組', 'Group'],
  ['th.registrar', '注册商', '註冊商', 'Registrar'],
  ['th.registrarPlatform', '注册商 / 托管', '註冊商 / 託管', 'Registrar / Host'],
  ['th.expire', '到期', '到期', 'Expiry'],
  ['th.expireDate', '到期日', '到期日', 'Expiry date'],
  ['th.remain', '剩余', '剩餘', 'Left'],
  ['th.ssl', 'SSL', 'SSL', 'SSL'],
  ['th.price', '价格', '價格', 'Price'],
  ['th.status', '状态', '狀態', 'Status'],
  ['th.action', '操作', '操作', 'Actions'],
  ['th.time', '时间', '時間', 'Time'],
  ['th.channel', '渠道', '頻道', 'Channel'],
  ['th.title', '标题', '標題', 'Title'],
  ['th.result', '结果', '結果', 'Result'],
  ['th.kind', '类型', '類型', 'Type'],
  ['th.detail', '结果', '結果', 'Detail'],
  ['th.field', '变更项', '變更項', 'Field'],
  ['th.old', '旧值', '舊值', 'Old value'],
  ['th.new', '新值', '新值', 'New value'],
  ['th.snapshot', '快照', '快照', 'Snapshot'],

  ['result.success', '成功', '成功', 'Success'],
  ['result.fail', '失败', '失敗', 'Failed'],

  ['filter.searchPh', '搜索域名、注册商、托管、标签…', '搜尋網域、註冊商、託管、標籤…', 'Search domain, registrar, host, tags…'],
  ['filter.group', '分组', '分組', 'Group'],
  ['filter.status', '状态', '狀態', 'Status'],
  ['filter.all', '全部状态', '全部狀態', 'All statuses'],
  ['filter.expiring', '30天内到期', '30 天內到期', 'Expiring in 30 days'],
  ['filter.expired', '已过期', '已過期', 'Expired'],
  ['filter.missing', '日期待补全', '日期待補全', 'Dates missing'],
  ['filter.active', '使用中', '使用中', 'Active'],
  ['filter.clear', '清除', '清除', 'Clear'],
  ['filter.export', '导出结果', '匯出結果', 'Export results'],
  ['filter.exportTitle', '导出当前筛选结果', '匯出目前篩選結果', 'Export current filtered results'],
  ['filter.allGroups', '全部分组', '全部分組', 'All groups'],
  ['filter.ungrouped', '未分组', '未分組', 'Ungrouped'],
  ['filter.countAll', '共 <b>{n}</b> 个域名', '共 <b>{n}</b> 個網域', '<b>{n}</b> domains total'],
  ['filter.countFiltered', '筛选出 <b>{n}</b> / {total} 个域名', '篩選出 <b>{n}</b> / {total} 個網域', 'Filtered <b>{n}</b> / {total} domains'],
  ['empty.domains', '没有匹配的域名，点击“添加域名”开始', '沒有符合的網域，點擊「新增網域」開始', 'No matching domains. Click "Add domain" to start.'],
  ['hint.scrollTable', '← 左右滑动表格可查看状态与操作 →', '← 左右滑動表格可查看狀態與操作 →', '← Swipe the table to see status and actions →'],
  ['status.active', '使用中', '使用中', 'Active'],
  ['status.renewed', '已续费', '已續費', 'Renewed'],
  ['status.pending', '待评估', '待評估', 'Pending'],
  ['status.abandoned', '已放弃', '已放棄', 'Abandoned'],
  ['status.untested', '未检测', '未偵測', 'Not checked'],

  ['action.renew', '去续费', '去續費', 'Renew'],
  ['action.renewTitle', '打开续费链接', '開啟續費連結', 'Open renewal link'],
  ['action.fill', '补日期', '補日期', 'Fill date'],
  ['action.fillTitle', '手动补到期日期', '手動補到期日期', 'Fill expiry date manually'],
  ['action.edit', '编辑', '編輯', 'Edit'],
  ['action.check', '检查', '檢查', 'Check'],
  ['action.delete', '删除', '刪除', 'Delete'],
  ['confirm.delete', '确定删除 {name} 吗？此操作不可撤销。', '確定刪除 {name} 嗎？此操作無法復原。', 'Delete {name}? This cannot be undone.'],
  ['msg.deleted', '已删除', '已刪除', 'Deleted'],
  ['msg.checking', '正在检查 {name}…', '正在檢查 {name}…', 'Checking {name}…'],
  ['msg.checkingAll', '正在检查全部域名，WHOIS / SSL / DNS 可能需要几十秒…', '正在檢查全部網域，WHOIS / SSL / DNS 可能需要幾十秒…', 'Checking all domains, WHOIS / SSL / DNS may take a while…'],
  ['msg.checkDone', '{name} 检查完成', '{name} 檢查完成', '{name} check complete'],
  ['msg.fxRefreshed', '汇率已更新', '匯率已更新', 'Rates updated'],
  ['msg.fxRefreshFail', '汇率拉取失败，已沿用上次缓存（如有）', '匯率拉取失敗，已沿用上次快取（如有）', 'Rate fetch failed; last cache kept (if any)'],
  ['passkey.unsupported', '当前浏览器或设备不支持 Passkey，请使用密码登录。', '目前瀏覽器或裝置不支援 Passkey，請使用密碼登入。', 'Passkey is not supported here. Please sign in with your password.'],
  ['passkey.cancelled', '已取消 Passkey 操作', '已取消 Passkey 操作', 'Passkey operation cancelled'],
  ['passkey.failed', 'Passkey 登录失败', 'Passkey 登入失敗', 'Passkey sign-in failed'],
  ['passkey.never', '从未使用', '從未使用', 'Never'],
  ['passkey.unnamed', '未命名 Passkey', '未命名 Passkey', 'Unnamed Passkey'],
  ['passkey.created', '注册于', '註冊於', 'Registered'],
  ['passkey.lastUsed', '最近使用', '最近使用', 'Last used'],
  ['passkey.delete', '删除', '刪除', 'Delete'],
  ['passkey.empty', '还没有注册 Passkey。', '還沒有註冊 Passkey。', 'No Passkey registered yet.'],
  ['passkey.name', '名称（可选）', '名稱（選用）', 'Name (optional)'],
  ['passkey.namePh', '例如：我的笔记本', '例如：我的筆電', 'e.g. My laptop'],
  ['passkey.add', '添加 Passkey', '新增 Passkey', 'Add Passkey'],
  ['passkey.recommend', '推荐在系统设置中为当前设备创建 Passkey；浏览器会调用指纹、面容或设备 PIN 完成验证。', '推薦在系統設定中為目前裝置建立 Passkey；瀏覽器會呼叫指紋、面容或裝置 PIN 完成驗證。', 'Create a Passkey for this device in your system settings; the browser will use fingerprint, face, or device PIN.'],
  ['passkey.needPwd', '请输入访问密码以确认注册', '請輸入訪問密碼以確認註冊', 'Enter your password to confirm registration'],
  ['passkey.added', 'Passkey 已注册', 'Passkey 已註冊', 'Passkey registered'],
  ['passkey.deletePwd', '输入访问密码以确认删除该 Passkey：', '輸入訪問密碼以確認刪除該 Passkey：', 'Enter your password to delete this Passkey:'],
  ['passkey.deleted', 'Passkey 已删除', 'Passkey 已刪除', 'Passkey deleted'],
  ['msg.checkAllDone', '检查完成：{n} 个域名', '檢查完成：{n} 個網域', 'Check complete: {n} domains'],
  ['msg.errors', '{n} 条错误', '{n} 條錯誤', '{n} errors'],
  ['msg.noRenewUrl', '还没有续费链接，先在编辑里补一个吧', '還沒有續費連結，先在編輯裡補一個吧', 'No renewal link yet, add one in edit'],
  ['msg.loadFail', '加载失败：{msg}', '載入失敗：{msg}', 'Load failed: {msg}'],

  ['cost.unknown', '未知', '未知', 'Unknown'],
  ['cost.free', '免费', '免費', 'Free'],
  ['cost.estimateTitle', '估算：1 {code} ≈ {rate} {base}（汇率 {date}），仅供参考', '估算：1 {code} ≈ {rate} {base}（匯率 {date}），僅供參考', 'Estimate: 1 {code} ≈ {rate} {base} (rate {date}); for reference only'],
  ['cost.estimateHint', '按 {date} 汇率估算 · 原币见明细', '依 {date} 匯率估算 · 原幣見明細', 'Estimated at rates from {date} · original breakdown below'],
  ['cost.estimateHintManual', '按手动汇率估算 · 原币见明细', '依手動匯率估算 · 原幣見明細', 'Estimated at manual rates · original breakdown below'],
  ['cost.manualRate', '手动汇率', '手動匯率', 'manual rate'],
  ['cost.rateUnknown', '未标注日期', '未標註日期', 'undated'],
  ['days.unknown', '未知', '未知', 'Unknown'],
  ['days.expired', '已过期 {n} 天', '已過期 {n} 天', 'Expired {n}d ago'],
  ['days.left', '{n} 天', '{n} 天', '{n}d'],
  ['days.pending', '待补全', '待補全', 'Missing'],
  ['link.openNew', '在新窗口打开 {name}', '在新視窗開啟 {name}', 'Open {name} in a new tab'],
  ['link.copyTitle', '点击复制域名', '點擊複製網域', 'Click to copy domain'],
  ['msg.copied', '已复制：{name}', '已複製：{name}', 'Copied: {name}'],
  ['msg.copyFail', '复制失败，请手动选择文本', '複製失敗，請手動選取文字', 'Copy failed, please select the text manually'],

  ['export.none', '没有可导出的域名', '沒有可匯出的網域', 'No domains to export'],
  ['export.done', '已导出 {n} 个域名{label}', '已匯出 {n} 個網域{label}', 'Exported {n} domains{label}'],
  ['export.all', '全部域名', '全部網域', 'All domains'],
  ['export.filtered', '筛选结果', '篩選結果', 'Filtered results'],
  ['export.count', '{n} 个域名', '{n} 個網域', '{n} domains'],

  ['import.title', 'CSV 批量导入', 'CSV 批次匯入', 'CSV bulk import'],
  ['import.desc', '支持中文/英文表头，UTF-8 与 GBK 编码', '支援中文/英文表頭，UTF-8 與 GBK 編碼', 'Chinese/English headers, UTF-8 and GBK'],
  ['import.drop', '点击选择 CSV 文件，或把内容粘贴到下方', '點擊選擇 CSV 檔案，或將內容貼到下方', 'Click to choose a CSV file, or paste below'],
  ['import.ph', '域名,分组,注册商,托管平台,到期日期,续费价格,价格未知\nexample.com,个人,阿里云,Cloudflare,2027-03-01,68,否', '網域,分組,註冊商,托管平台,到期日期,續費價格,價格未知\nexample.com,個人,阿里雲,Cloudflare,2027-03-01,68,否', 'Domain,Group,Registrar,Platform,Expiry,Price,Price unknown\nexample.com,Personal,Alibaba,Cloudflare,2027-03-01,68,No'],
  ['import.btn', '导入域名', '匯入網域', 'Import domains'],
  ['import.clear', '清空', '清空', 'Clear'],
  ['import.selected', '已选择文件：{name}（点击“导入域名”开始）', '已選擇檔案：{name}（點擊「匯入網域」開始）', 'Selected: {name} (click "Import domains")'],
  ['import.empty', '请先选择文件或粘贴 CSV 内容', '請先選擇檔案或貼上 CSV 內容', 'Choose a file or paste CSV content first'],
  ['import.parsed', '解析 {parsed} 行，导入/更新 {n} 个域名。', '解析 {parsed} 行，匯入/更新 {n} 個網域。', 'Parsed {parsed} rows, imported/updated {n} domains.'],
  ['import.autocheck', '其中 {n} 个新域名已完成首次检查。', '其中 {n} 個新網域已完成首次檢查。', '{n} new domains were checked.'],
  ['import.issue', '问题行：', '問題行：', 'Problem rows:'],
  ['import.done', '导入完成：{n} 个域名，首次检查 {checked} 个', '匯入完成：{n} 個網域，首次檢查 {checked} 個', 'Imported {n} domains, checked {checked}'],
  ['export.cardTitle', '导出为 CSV', '匯出為 CSV', 'Export to CSV'],
  ['export.cardDesc', '备份台账，可再次导入本系统', '備份台帳，可再次匯入本系統', 'Back up your ledger, re-importable'],
  ['export.cardDesc2', '导出全部字段，包含分组、到期日、价格与状态。', '匯出全部欄位，包含分組、到期日、價格與狀態。', 'Export all fields: groups, expiry, price and status.'],
  ['export.btn', '下载 CSV 文件', '下載 CSV 檔案', 'Download CSV'],
  ['export.tip', '如需只导出部分域名，可先在域名列表筛选，再从列表页导出。', '如需只匯出部分網域，可先在網域列表篩選，再從列表頁匯出。', 'To export selected domains, filter the list and export there.'],

  ['set.reminder', '提醒规则', '提醒規則', 'Reminders'],
  ['set.email', '邮件通知', '郵件通知', 'Email'],
  ['set.telegram', 'Telegram', 'Telegram', 'Telegram'],
  ['set.webhook', 'Webhook', 'Webhook', 'Webhook'],
  ['set.collect', '数据采集', '資料採集', 'Collection'],
  ['set.registrars', '注册商同步', '註冊商同步', 'Registrars'],
  ['set.password', '修改密码', '修改密碼', 'Password'],
  ['set.preferences', '界面偏好', '介面偏好', 'Preferences'],
  ['set.currency', '汇率换算', '匯率換算', 'Currency'],
  ['set.save', '保存设置', '儲存設定', 'Save settings'],
  ['set.test', '发送测试通知', '傳送測試通知', 'Send test'],
  ['set.testResult', '测试通知：{result}', '測試通知：{result}', 'Test notification: {result}'],
  ['set.noChannel', '未启用任何渠道', '未啟用任何頻道', 'No channel enabled'],
  ['set.saved', '设置已保存到本地', '設定已儲存到本地', 'Settings saved locally'],
  ['set.savedHint', '✓ 已保存', '✓ 已儲存', '✓ Saved'],
  ['set.reminderTitle', '提醒规则', '提醒規則', 'Reminder rules'],
  ['set.reminderDesc', '到期天数用英文逗号分隔，只有精确命中时才会提醒。', '到期天數用英文逗號分隔，只有精確命中時才會提醒。', 'Comma-separated days; alerts fire only on exact matches.'],
  ['set.warningDays', '提前提醒天数', '提前提醒天數', 'Warning days'],
  ['set.sslDays', 'SSL 提前告警天数', 'SSL 提前告警天數', 'SSL warning days'],
  ['set.interval', '检查间隔（小时）', '檢查間隔（小時）', 'Check interval (hours)'],
  ['set.notifyOnCheck', '检查后自动发送提醒', '檢查後自動傳送提醒', 'Send reminders after check'],
  ['set.changeAlerts', '检测到域名异动时发送告警', '偵測到網域異動時傳送告警', 'Alert on detected domain changes'],
  ['set.emailEnable', '启用邮件', '啟用郵件', 'Enable email'],
  ['set.enable', '启用', '啟用', 'Enable'],
  ['set.smtpHost', 'SMTP 主机', 'SMTP 主機', 'SMTP host'],
  ['set.port', '端口', '連接埠', 'Port'],
  ['set.useTls', '使用 TLS', '使用 TLS', 'Use TLS'],
  ['set.username', '用户名', '使用者名稱', 'Username'],
  ['set.pwd', '密码', '密碼', 'Password'],
  ['set.from', '发件人', '寄件者', 'From'],
  ['set.to', '收件人（多个用逗号分隔）', '收件者（多個用逗號分隔）', 'Recipients (comma-separated)'],
  ['set.tgEnable', '启用 Telegram', '啟用 Telegram', 'Enable Telegram'],
  ['set.chatId', 'Chat ID', 'Chat ID', 'Chat ID'],
  ['set.webhookEnable', '启用 Webhook', '啟用 Webhook', 'Enable Webhook'],
  ['set.url', '地址', '網址', 'URL'],
  ['set.method', '方法', '方法', 'Method'],
  ['set.collectTitle', '数据采集开关', '資料採集開關', 'Collection switches'],
  ['set.collectDesc', '三项采集默认全开，不可关闭，以保证“检查”始终能查到数据。', '三項採集預設全開，不可關閉，以確保「檢查」總能查到資料。', 'All three collectors stay on so checks always gather data.'],
  ['set.c1', 'WHOIS / RDAP 到期查询', 'WHOIS / RDAP 到期查詢', 'WHOIS / RDAP expiry lookup'],
  ['set.c2', 'SSL 证书检测', 'SSL 憑證偵測', 'SSL certificate check'],
  ['set.c3', 'DNS / HTTP 可用性检测', 'DNS / HTTP 可用性偵測', 'DNS / HTTP availability'],
  ['set.regTitle', '注册商 API 同步', '註冊商 API 同步', 'Registrar API sync'],
  ['set.regDesc', '启用的适配器会在同步时拉取域名并合并进台账。', '啟用的適配器會在同步時拉取網域並合併進台帳。', 'Enabled adapters pull domains and merge into the ledger.'],
  ['set.syncNow', '立即同步注册商域名', '立即同步註冊商網域', 'Sync registrars now'],
  ['set.syncDone', '同步完成：导入 {n} 个域名', '同步完成：匯入 {n} 個網域', 'Sync complete: imported {n} domains'],
  ['set.noAdapter', '当前没有已注册的注册商适配器。', '目前沒有已註冊的註冊商適配器。', 'No registrar adapters registered.'],
  ['set.pwdTitle', '修改密码', '修改密碼', 'Change password'],
  ['set.pwdDesc', '修改成功后所有设备需要重新登录。', '修改成功後所有裝置需要重新登入。', 'All devices must sign in again after changing.'],
  ['set.pwdOld', '原密码', '原密碼', 'Current password'],
  ['set.pwdNew', '新密码（至少 8 位）', '新密碼（至少 8 位）', 'New password (min 8 chars)'],
  ['set.pwdConfirm', '确认新密码', '確認新密碼', 'Confirm new password'],
  ['set.pwdChange', '修改密码', '修改密碼', 'Change password'],
  ['set.pwdMismatch', '两次输入的新密码不一致', '兩次輸入的新密碼不一致', 'New passwords do not match'],
  ['set.pwdChanged', '密码已修改，请重新登录', '密碼已修改，請重新登入', 'Password changed, please sign in again'],

  ['auth.code', '验证码 / 恢复码', '驗證碼 / 復原碼', 'Code / recovery code'],

  ['set.totpNav', '两步验证', '兩步驟驗證', 'Two-factor auth'],
  ['set.passkeyNav', 'Passkey', 'Passkey', 'Passkey'],
  ['set.passkeyTitle', 'Passkey 无密码登录', 'Passkey 無密碼登入', 'Passwordless sign-in with Passkey'],
  ['set.passkeyDesc', '用设备生物识别或硬件密钥登录，无需输入密码。私钥只保存在你的设备中，服务器仅保存公钥。', '用裝置生物辨識或硬體金鑰登入，無需輸入密碼。私鑰只保存在你的裝置中，伺服器僅保存公鑰。', 'Sign in with biometrics or a hardware key — no password needed. Private keys stay on your devices; only public keys are stored here.'],
  ['set.passkeyHint', '注册新的 Passkey 需要复核访问密码；删除同样需要密码。建议至少保留密码登录作为备用。', '註冊新的 Passkey 需要覆核訪問密碼；刪除同樣需要密碼。建議至少保留密碼登入作為備用。', 'Registering or removing a Passkey requires your password. Keep password sign-in as a backup.'],
  ['set.passkeyLoading', '正在读取 Passkey 列表…', '正在讀取 Passkey 清單…', 'Loading Passkeys…'],
  ['set.totpTitle', '两步验证 (TOTP)', '兩步驟驗證 (TOTP)', 'Two-factor authentication (TOTP)'],
  ['set.totpDesc', '登录时除密码外再输入验证器 App 的 6 位动态码，即使密码泄露也无法登录。', '登入時除密碼外再輸入驗證器 App 的 6 位動態碼，即使密碼外洩也無法登入。', 'Require a 6-digit code from your authenticator app in addition to your password.'],
  ['set.totpLoading', '正在读取两步验证状态…', '正在讀取兩步驟驗證狀態…', 'Loading two-factor status…'],
  ['set.totpOff', '未启用', '未啟用', 'Disabled'],
  ['set.totpOffDesc', '当前只需密码即可登录。启用后需要验证器 App 生成动态码。', '目前只需密碼即可登入。啟用後需要驗證器 App 產生動態碼。', 'Only a password is required now. Enable to require an authenticator code.'],
  ['set.totpOn', '已启用', '已啟用', 'Enabled'],
  ['set.totpOnDesc', '登录需要密码 + 验证器动态码。手机丢失时可用恢复码登录。', '登入需要密碼 + 驗證器動態碼。手機遺失時可用復原碼登入。', 'Sign-in needs your password plus an authenticator code. Use a recovery code if you lose your device.'],
  ['set.totpPending', '待验证', '待驗證', 'Pending verification'],
  ['set.totpStart', '开始设置', '開始設定', 'Set up'],
  ['set.totpStep1', '用验证器 App 扫描下方二维码添加账号；若无法扫码，可复制验证器链接或手动输入密钥。支持 Google Authenticator、Microsoft Authenticator、1Password、Authy 等：', '用驗證器 App 掃描下方 QR 碼新增帳號；若無法掃碼，可複製驗證器連結或手動輸入金鑰。支援 Google Authenticator、Microsoft Authenticator、1Password、Authy 等：', 'Scan the QR code below with your authenticator app; if scanning is unavailable, copy the setup link or enter the key manually. Works with Google Authenticator, Microsoft Authenticator, 1Password, Authy, etc.:'],
  ['set.totpManualHint', '手动输入时选择 TOTP / 基于时间，算法 SHA1、6 位、30 秒。', '手動輸入時選擇 TOTP / 基於時間，演算法 SHA1、6 位、30 秒。', 'For manual entry choose TOTP / time-based, SHA1, 6 digits, 30 seconds.'],
  ['set.totpCopySecret', '复制密钥', '複製金鑰', 'Copy key'],
  ['set.totpCopyUri', '复制验证器链接', '複製驗證器連結', 'Copy setup link'],
  ['set.totpUriHint', '在验证器 App 中选择「从链接导入」并粘贴；部分 App 识别链接后会自动填入密钥。', '在驗證器 App 中選擇「從連結匯入」並貼上；部分 App 識別連結後會自動填入金鑰。', 'Choose "import from link" in your authenticator app and paste; some apps fill in the key automatically.'],
  ['set.totpCopyRecovery', '复制恢复码', '複製復原碼', 'Copy codes'],
  ['set.totpCode', '6 位验证码', '6 位驗證碼', '6-digit code'],
  ['set.totpCodeInvalid', '请输入 6 位数字验证码', '請輸入 6 位數字驗證碼', 'Enter a 6-digit code'],
  ['set.totpEnable', '验证并启用', '驗證並啟用', 'Verify and enable'],
  ['set.totpCancel', '取消设置', '取消設定', 'Cancel setup'],
  ['set.totpRecoveryTitle', '请保存恢复码', '請儲存復原碼', 'Save your recovery codes'],
  ['set.totpRecoveryDesc', '每个恢复码只能使用一次，丢失手机时可用它登录。请离线保存，页面关闭后不再显示。', '每個復原碼只能使用一次，遺失手機時可用它登入。請離線儲存，頁面關閉後不再顯示。', 'Each code works once and lets you sign in if you lose your device. Save them offline; they will not be shown again.'],
  ['set.totpRecoveryLeft', '剩余 {n} 个恢复码', '剩餘 {n} 個復原碼', '{n} recovery codes left'],
  ['set.totpSaved', '我已妥善保存', '我已妥善儲存', 'I saved them'],
  ['set.totpRegenerate', '重新生成恢复码', '重新產生復原碼', 'Regenerate codes'],
  ['set.totpRegenerateDesc', '旧的恢复码会立即全部失效。需输入访问密码与当前验证码。', '舊的復原碼會立即全部失效。需輸入訪問密碼與當前驗證碼。', 'All old codes become invalid immediately. Requires your password and a current code.'],
  ['set.totpDisable', '关闭两步验证', '關閉兩步驟驗證', 'Disable two-factor auth'],
  ['set.totpDisableDesc', '关闭后登录只需密码。需输入访问密码与当前验证码。', '關閉後登入只需密碼。需輸入訪問密碼與當前驗證碼。', 'After disabling, only a password is needed. Requires your password and a current code.'],
  ['set.totpDisabled', '两步验证已关闭，请重新登录', '兩步驟驗證已關閉，請重新登入', 'Two-factor auth disabled, please sign in again'],
  ['set.copied', '已复制到剪贴板', '已複製到剪貼簿', 'Copied to clipboard'],
  ['set.prefTitle', '界面偏好', '介面偏好', 'Interface preferences'],
  ['set.prefDesc', '语言与主题会自动按你的系统设定，也可以在这里手动指定。', '語言與主題會自動依你的系統設定，也可以這裡手動指定。', 'Language and theme follow your system by default, or set them here.'],
  ['set.language', '界面语言', '介面語言', 'Language'],
  ['set.theme', '外观主题', '外觀主題', 'Theme'],
  ['set.langAuto', '跟随浏览器（自动）', '跟隨瀏覽器（自動）', 'Follow browser (auto)'],
  ['set.themeAuto', '跟随系统（自动）', '跟隨系統（自動）', 'Follow system (auto)'],
  ['set.themeLight', '浅色', '淺色', 'Light'],
  ['set.themeDark', '深色', '深色', 'Dark'],
  ['set.timezone', '时间时区', '時間時區', 'Time zone'],
  ['set.timezoneHint', '日志时间按所选时区显示，到期天数按该时区的“今天”计算。使用固定 UTC 偏移，不自动处理夏令时。', '日誌時間依所選時區顯示，到期天數依該時區的「今天」計算。使用固定 UTC 偏移，不自動處理夏令時間。', 'Log timestamps follow the selected time zone, and expiry days use “today” in that zone. Fixed UTC offsets; daylight saving is not applied.'],
  ['tz.8', 'UTC+08:00 · 北京 / 新加坡', 'UTC+08:00 · 北京 / 新加坡', 'UTC+08:00 · Beijing / Singapore'],
  ['tz.9', 'UTC+09:00 · 东京 / 首尔', 'UTC+09:00 · 東京 / 首爾', 'UTC+09:00 · Tokyo / Seoul'],
  ['tz.10', 'UTC+10:00 · 悉尼', 'UTC+10:00 · 雪梨', 'UTC+10:00 · Sydney'],
  ['tz.530', 'UTC+05:30 · 印度', 'UTC+05:30 · 印度', 'UTC+05:30 · India'],
  ['tz.1', 'UTC+01:00 · 中欧', 'UTC+01:00 · 中歐', 'UTC+01:00 · Central Europe'],
  ['tz.0', 'UTC+00:00 · 协调世界时', 'UTC+00:00 · 協調世界時', 'UTC+00:00 · Coordinated Universal Time'],
  ['tz.m5', 'UTC-05:00 · 纽约', 'UTC-05:00 · 紐約', 'UTC-05:00 · New York'],
  ['tz.m8', 'UTC-08:00 · 洛杉矶', 'UTC-08:00 · 洛杉磯', 'UTC-08:00 · Los Angeles'],

  ['dlg.add', '添加域名', '新增網域', 'Add domain'],
  ['dlg.edit', '编辑域名', '編輯網域', 'Edit domain'],
  ['dlg.domain', '域名 *', '網域 *', 'Domain *'],
  ['dlg.group', '分组', '分組', 'Group'],
  ['dlg.groupPh', '个人 / 工作', '個人 / 工作', 'Personal / Work'],
  ['dlg.registrar', '注册商', '註冊商', 'Registrar'],
  ['dlg.registrarPh', '阿里云 / Spaceship', '阿里雲 / Spaceship', 'Alibaba / Spaceship'],
  ['dlg.hosting', '托管 / CDN 平台', '托管 / CDN 平台', 'Hosting / CDN'],
  ['dlg.hostingPh', 'Cloudflare / Vercel', 'Cloudflare / Vercel', 'Cloudflare / Vercel'],
  ['dlg.registerDate', '注册日期', '註冊日期', 'Registration date'],
  ['dlg.expireDate', '到期日期', '到期日期', 'Expiry date'],
  ['dlg.costState', '价格状态', '價格狀態', 'Price status'],
  ['dlg.costKnown', '已知价格', '已知價格', 'Known price'],
  ['dlg.costFree', '免费', '免費', 'Free'],
  ['dlg.costUnknown', '未知', '未知', 'Unknown'],
  ['dlg.renewalCost', '续费价格', '續費價格', 'Renewal price'],
  ['dlg.currency', '币种', '幣種', 'Currency'],
  ['dlg.status', '状态', '狀態', 'Status'],
  ['dlg.tags', '标签', '標籤', 'Tags'],
  ['dlg.tagsPh', '主站,重要', '主站,重要', 'main,important'],
  ['dlg.renewUrl', '续费链接', '續費連結', 'Renewal link'],
  ['dlg.notes', '备注', '備註', 'Notes'],
  ['dlg.notesPh', '免费子域，需在平台后台手动续期…', '免費子網域，需在平台後台手動續期…', 'Free subdomain, renew manually in the platform…'],
  ['dlg.autoCheck', '自动采集 WHOIS / SSL / 可用性', '自動採集 WHOIS / SSL / 可用性', 'Auto-collect WHOIS / SSL / availability'],
  ['dlg.hint', '提示：手动填写的注册/到期日期会被锁定，不会被自动采集覆盖；免费子域查不到日期时可以直接在这里填。', '提示：手動填寫的註冊/到期日期會被鎖定，不會被自動採集覆蓋；免費子網域查不到日期時可直接這裡填。', 'Tip: manual dates are locked and never overwritten. Fill here for free subdomains with no lookup data.'],
  ['dlg.cancel', '取消', '取消', 'Cancel'],
  ['dlg.save', '保存并自动检查', '儲存並自動檢查', 'Save and auto-check'],
  ['dlg.domainRequired', '域名不能为空', '網域不能為空', 'Domain cannot be empty'],

  ['log.notify', '通知记录', '通知記錄', 'Notifications'],
  ['log.check', '检查记录', '檢查記錄', 'Checks'],

  ['change.title', '异动事件', '異動事件', 'Change events'],
  ['change.desc', '关键字段发生变化时自动记录，点击域名可查看其快照时间线', '關鍵欄位變化時自動記錄，點擊網域可查看其快照時間軸', 'Recorded when key fields change. Click a domain to view its snapshot timeline'],
  ['change.timeline', '快照时间线', '快照時間軸', 'Snapshot timeline'],
  ['change.timelineDesc', '每次检查保存的字段快照，按时间倒序', '每次檢查儲存的欄位快照，依時間倒序', 'Field snapshots from each check, newest first'],
  ['change.noChange', '未检测到异动', '未偵測到異動', 'No changes detected'],
  ['change.week', '近 7 天', '近 7 天', 'Last 7 days'],
  ['change.all', '全部', '全部', 'All'],
  ['change.field.expire_date', '到期日期', '到期日期', 'Expiry date'],
  ['change.field.register_date', '注册日期', '註冊日期', 'Registration date'],
  ['change.field.registrar', '注册商', '註冊商', 'Registrar'],
  ['change.field.whois_owner', 'WHOIS 注册人', 'WHOIS 註冊人', 'WHOIS owner'],
  ['change.field.nameservers', 'NS 服务器', 'NS 伺服器', 'Nameservers'],
  ['change.field.ips', '解析 IP', '解析 IP', 'IP addresses'],
  ['change.field.ssl_issuer', 'SSL 颁发者', 'SSL 頒發者', 'SSL issuer'],
  ['change.field.ssl_expire_date', 'SSL 到期日期', 'SSL 到期日期', 'SSL expiry'],
  ['change.field.health_status', '可用性状态', '可用性狀態', 'Availability'],
  ['misc.emptyValue', '（空）', '（空）', '(empty)'],
  ['misc.view', '查看快照', '查看快照', 'View snapshots'],
  ['misc.close', '关闭', '關閉', 'Close'],

  // 高级筛选与视图
  ['filter.registrar', '注册商', '註冊商', 'Registrar'],
  ['filter.tag', '标签', '標籤', 'Tag'],
  ['filter.sort', '排序', '排序', 'Sort'],
  ['filter.view', '视图', '視圖', 'View'],
  ['filter.allRegistrars', '全部注册商', '全部註冊商', 'All registrars'],
  ['filter.allTags', '全部标签', '全部標籤', 'All tags'],
  ['filter.allViews', '全部域名', '全部網域', 'All domains'],
  ['filter.saveView', '保存当前筛选为视图', '儲存目前篩選為視圖', 'Save current filters as view'],
  ['filter.viewName', '给这个视图起个名字：', '為這個視圖取個名字：', 'Name this view:'],
  ['filter.more', '更多筛选', '更多篩選', 'More filters'],
  ['filter.less', '收起筛选', '收起篩選', 'Fewer filters'],
  ['filter.viewSaved', '已保存视图「{name}」', '已儲存視圖「{name}」', 'View "{name}" saved'],
  ['sort.expireAsc', '到期最近', '到期最近', 'Expiry: soonest'],
  ['sort.expireDesc', '到期最远', '到期最遠', 'Expiry: furthest'],
  ['sort.sslExpireAsc', 'SSL 到期最近', 'SSL 到期最近', 'SSL expiry: soonest'],
  ['sort.sslExpireDesc', 'SSL 到期最远', 'SSL 到期最遠', 'SSL expiry: furthest'],
  ['sort.costDesc', '价格最高', '價格最高', 'Cost: highest'],
  ['sort.domainAsc', '域名 A-Z', '網域 A-Z', 'Domain A-Z'],

  // 批量操作
  ['batch.edit', '批量编辑', '批量編輯', 'Bulk edit'],
  ['batch.delete', '批量删除', '批量刪除', 'Bulk delete'],
  ['batch.clear', '取消选择', '取消選取', 'Clear selection'],
  ['batch.selectAll', '全选当前结果', '全選目前結果', 'Select all visible'],
  ['batch.selected', '已选 {n} 个域名', '已選 {n} 個網域', '{n} domains selected'],
  ['batch.title', '批量编辑', '批量編輯', 'Bulk edit'],
  ['batch.hint', '留空的字段不会修改；“免费 / 未知”会直接生效，“已知价格”需填写金额。', '留空的欄位不會修改；「免費 / 未知」會直接生效，「已知價格」需填寫金額。', 'Leave a field blank to keep it. Free/Unknown apply directly; Known cost needs an amount.'],
  ['batch.hintCount', '将应用到已选的 {n} 个域名。', '將套用至已選的 {n} 個網域。', 'Applies to {n} selected domains.'],
  ['batch.keepPh', '不修改', '不修改', 'Unchanged'],
  ['batch.costState', '价格状态', '價格狀態', 'Cost state'],
  ['batch.keep', '不修改', '不修改', 'Unchanged'],
  ['batch.known', '已知价格', '已知價格', 'Known cost'],
  ['batch.free', '免费', '免費', 'Free'],
  ['batch.unknown', '未知', '未知', 'Unknown'],
  ['batch.apply', '应用到所选域名', '套用至所選網域', 'Apply to selected'],
  ['batch.badCost', '请输入有效的金额', '請輸入有效的金額', 'Enter a valid amount'],
  ['batch.nothing', '没有需要修改的字段', '沒有需要修改的欄位', 'Nothing to change'],
  ['batch.done', '已更新 {n} 个域名', '已更新 {n} 個網域', 'Updated {n} domains'],
  ['batch.deleteConfirm', '确定删除选中的 {n} 个域名？此操作不可撤销。', '確定刪除選取的 {n} 個網域？此操作無法復原。', 'Delete {n} selected domains? This cannot be undone.'],
  ['batch.deleted', '已删除 {n} 个域名', '已刪除 {n} 個網域', 'Deleted {n} domains'],

  // 备份与恢复
  ['set.backup', '备份与恢复', '備份與還原', 'Backup & Restore'],
  ['set.fxTitle', '汇率换算', '匯率換算', 'Currency conversion'],
  ['set.fxDesc', '原币价格始终按合同价保存；这里只设置用于比较的估算基准币种。', '原幣價格始終依合約價儲存；這裡只設定用於比較的估算基準幣別。', 'Original prices are always kept as charged. This only sets the display currency used for estimates.'],
  ['set.fxBase', '基准币种', '基準幣別', 'Base currency'],
  ['set.fxAuto', '每日自动更新汇率', '每日自動更新匯率', 'Update rates daily'],
  ['set.fxAutoHint', '开启后首次使用/每天首次打开时会联网拉取一次；失败时沿用上次缓存，不影响其他功能。', '開啟後首次使用／每天首次開啟時會連網拉取一次；失敗時沿用上次快取，不影響其他功能。', 'When enabled, rates are fetched once per day on first use. Failures fall back to the last cached rates.'],
  ['set.fxStatus', '汇率缓存：{date} · 来源 {source}', '匯率快取：{date} · 來源 {source}', 'Rate cache: {date} · source {source}'],
  ['set.fxNoCache', '尚无汇率缓存，可手动填写下方汇率或点击刷新。', '尚無匯率快取，可手動填寫下方匯率或點擊重新整理。', 'No cached rates yet. Fill in manual rates below or refresh.'],
  ['set.fxManualOnly', '当前使用手动汇率（无联网缓存）。', '目前使用手動匯率（無連線快取）。', 'Using manual rates only (no network cache).'],
  ['set.fxStale', '当前汇率不是今天的缓存，仍是估算参考值。', '目前匯率不是今天的快取，仍是估算參考值。', 'Cached rates are not from today; values are still estimates.'],
  ['set.fxRefresh', '立即刷新汇率', '立即重新整理匯率', 'Refresh rates now'],
  ['set.fxCurrentTitle', '当前生效汇率', '目前生效匯率', 'Current rates'],
  ['set.fxRatePlaceholder', '当前 {rate}', '目前 {rate}', 'current {rate}'],
  ['set.fxManualTitle', '手动汇率（可选）', '手動匯率（選用）', 'Manual rates (optional)'],
  ['set.fxManualDesc', '不想联网时可直接填写：1 单位外币等于多少基准币种。', '不想連網時可直接填寫：1 單位外幣等於多少基準幣別。', 'To stay offline, enter how many units of the base currency one foreign unit equals.'],
  ['set.fxRate', '1 {code} = ? {base}', '1 {code} = ? {base}', '1 {code} = ? {base}'],
  ['set.fxManualHint', '手动汇率优先于自动缓存；切换基准币种后需要重新填写。', '手動匯率優先於自動快取；切換基準幣別後需要重新填寫。', 'Manual rates override cached rates. Re-enter them after changing the base currency.'],
  ['set.backupTitle', '完整备份', '完整備份', 'Full backup'],
  ['set.backupDesc', '导出全部域名、设置、快照与异动记录；恢复会覆盖当前全部数据。', '匯出全部網域、設定、快照與異動記錄；還原會覆蓋目前全部資料。', 'Export all domains, settings, snapshots and change history. Restoring overwrites all current data.'],
  ['set.backupHint', '备份文件包含通知密钥，请妥善保管。恢复前建议先下载一份当前备份。', '備份檔案包含通知金鑰，請妥善保管。還原前建議先下載一份目前備份。', 'The backup contains notification credentials. Keep it safe and download a current backup before restoring.'],
  ['set.downloadBackup', '下载完整备份', '下載完整備份', 'Download backup'],
  ['set.restoreBackup', '从文件恢复', '從檔案還原', 'Restore from file'],
  ['set.backupDone', '备份已下载', '備份已下載', 'Backup downloaded'],
  ['set.backupInvalid', '备份文件格式无效', '備份檔案格式無效', 'Invalid backup file'],
  ['set.restoreConfirm', '恢复会覆盖当前全部数据，确定继续？', '還原會覆蓋目前全部資料，確定繼續？', 'Restoring overwrites all current data. Continue?'],
  ['set.restored', '已恢复 {n} 条记录', '已還原 {n} 筆記錄', 'Restored {n} records'],

  // 操作审计
  ['log.audit', '操作记录', '操作記錄', 'Activity'],
  ['audit.action', '操作', '操作', 'Action'],
  ['audit.detail', '详情', '詳情', 'Details'],
  ['empty.audit', '暂无操作记录', '暫無操作記錄', 'No activity recorded'],
  ['audit.domain_create', '新增域名', '新增網域', 'Domain added'],
  ['audit.domain_update', '修改域名', '修改網域', 'Domain updated'],
  ['audit.domain_delete', '删除域名', '刪除網域', 'Domain deleted'],
  ['audit.import', '批量导入', '批次匯入', 'Import'],
  ['audit.config_update', '修改设置', '修改設定', 'Settings updated'],
  ['audit.registrar_sync', '注册商同步', '註冊商同步', 'Registrar sync'],
  ['audit.password_change', '修改密码', '修改密碼', 'Password changed'],
  ['audit.batch_update', '批量修改', '批量修改', 'Bulk update'],
  ['audit.batch_delete', '批量删除', '批量刪除', 'Bulk delete'],
  ['audit.backup_restore', '备份恢复', '備份還原', 'Backup restored'],
  ['dlg.monitorMode', '监控范围', '監控範圍', 'Monitor scope'],
  ['dlg.remindDays', '提醒天数（覆盖全局）', '提醒天數（覆蓋全局）', 'Reminder days (override)'],
  ['dlg.remindDaysPh', '留空跟随全局 · 例：180,90,30,7', '留空跟隨全局 · 例：180,90,30,7', 'Blank = global · e.g. 180,90,30,7'],
  ['list.remind', '提醒 {days} 天', '提醒 {days} 天', 'Remind {days}d'],
  ['held.years', '持有 {y} 年 {m} 个月', '持有 {y} 年 {m} 個月', 'Held {y}y {m}mo'],
  ['held.yearsOnly', '持有 {y} 年', '持有 {y} 年', 'Held {y}y'],
  ['held.months', '持有 {m} 个月', '持有 {m} 個月', 'Held {m}mo'],
  ['held.days', '持有 {d} 天', '持有 {d} 天', 'Held {d}d'],
  ['held.title', '注册于 {date}', '註冊於 {date}', 'Registered {date}'],
  ['mode.full', '完整（到期 + SSL）', '完整（到期 + SSL）', 'Full (expiry + SSL)'],
  ['mode.sslOnly', '仅 SSL', '僅 SSL', 'SSL only'],
  ['mode.notTracked', '不关注', '不關注', 'Not tracked'],
  ['filter.monitor', '监控范围', '監控範圍', 'Monitor scope'],
  ['filter.allModes', '全部范围', '全部範圍', 'All scopes'],
];

const DICTS = { 'zh-CN': {}, 'zh-TW': {}, 'en': {} };
I18N_ROWS.forEach(([key, cn, tw, en]) => {
  DICTS['zh-CN'][key] = cn;
  DICTS['zh-TW'][key] = tw;
  DICTS['en'][key] = en;
});

const I18N = {
  LANG_KEY: 'dm_lang',
  lang: 'zh-CN',

  detect() {
    const nav = (navigator.language || navigator.userLanguage || '').toLowerCase();
    if (nav.startsWith('zh')) {
      if (/[-_]?(tw|hk|mo|hant)$/.test(nav) || nav === 'zh-tw' || nav === 'zh-hk') return 'zh-TW';
      return 'zh-CN';
    }
    return 'en';
  },

  init() {
    let saved = null;
    try { saved = localStorage.getItem(this.LANG_KEY); } catch (e) {}
    if (saved && DICTS[saved]) this.lang = saved;
    else { this.lang = this.detect(); this.persist(); }
    document.documentElement.lang = this.lang === 'zh-TW' ? 'zh-Hant' : (this.lang === 'zh-CN' ? 'zh-Hans' : 'en');
    this.applyStatic();
  },

  persist() {
    try { localStorage.setItem(this.LANG_KEY, this.lang); } catch (e) {}
  },

  set(lang) {
    if (!DICTS[lang]) return;
    this.lang = lang;
    this.persist();
    document.documentElement.lang = lang === 'zh-TW' ? 'zh-Hant' : (lang === 'zh-CN' ? 'zh-Hans' : 'en');
    this.applyStatic();
    if (typeof window.rerenderUI === 'function') window.rerenderUI();
  },

  t(key, vars) {
    let text = (DICTS[this.lang] && DICTS[this.lang][key]);
    if (text == null) text = DICTS['zh-CN'][key];
    if (text == null) text = key;
    if (vars) {
      Object.keys(vars).forEach((name) => {
        text = String(text).split('{' + name + '}').join(String(vars[name]));
      });
    }
    return text;
  },

  applyStatic() {
    document.querySelectorAll('[data-i18n]').forEach((el) => {
      el.textContent = this.t(el.dataset.i18n);
    });
    document.querySelectorAll('[data-i18n-title]').forEach((el) => {
      el.setAttribute('title', this.t(el.dataset.i18nTitle));
    });
    document.querySelectorAll('[data-i18n-ph]').forEach((el) => {
      el.setAttribute('placeholder', this.t(el.dataset.i18nPh));
    });
  },
};

/* ---------- 主题：浅色 / 深色 / 跟随系统 ---------- */
const Theme = {
  KEY: 'dm_theme',
  mode: 'auto',

  init() {
    let saved = null;
    try { saved = localStorage.getItem(this.KEY); } catch (e) {}
    this.mode = saved === 'light' || saved === 'dark' ? saved : 'auto';
    this.apply();
    if (window.matchMedia) {
      const mq = window.matchMedia('(prefers-color-scheme: dark)');
      if (mq.addEventListener) mq.addEventListener('change', () => { if (this.mode === 'auto') this.apply(); });
    }
  },

  isDark() {
    if (this.mode === 'dark') return true;
    if (this.mode === 'light') return false;
    return !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  },

  apply() {
    document.documentElement.dataset.theme = this.isDark() ? 'dark' : 'light';
    const btn = document.getElementById('btnTheme');
    if (btn) btn.setAttribute('title', I18N.t(this.isDark() ? 'set.themeLight' : 'set.themeDark'));
  },

  set(mode) {
    this.mode = mode;
    try { localStorage.setItem(this.KEY, mode); } catch (e) {}
    this.apply();
    if (typeof window.rerenderUI === 'function') window.rerenderUI();
  },

  toggle() {
    this.set(this.isDark() ? 'light' : 'dark');
  },
};

window.I18N = I18N;
window.Theme = Theme;
window.t = (key, vars) => I18N.t(key, vars);
