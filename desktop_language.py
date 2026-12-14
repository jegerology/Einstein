"""Local UI language mapping; no OS locale changes or external translations."""
_EN={
'可用':'Available','不可用':'Unavailable','部分异常':'Partial failure','未请求':'Not requested','清单无效':'Invalid registry',
'文件已校验，运行健康未验证':'Bytes verified; runtime untested','未激活':'Inactive','策略阻止':'Blocked by policy','策略无效':'Invalid policy','状态无效':'Invalid state','状态不可用':'State unavailable','文件损坏':'Invalid artifact','文件缺失':'Missing artifact','文件不可用':'Artifact unavailable','已领取':'Claimed','结果未知':'Unknown outcome','成功':'Succeeded','失败':'Failed','未知状态':'Unknown status',
'核心':'Core','基础状态，不代表生产验收':'Basic status, not production acceptance','设置':'Settings','任务历史':'Task history','组件':'Components','界面偏好':'Preferences','任务 / ':'Task / ','组件 / ':'Component / ','记录槽位 ':'Record slot ',
'Einstein | 本地管理中心':'Einstein | Local workbench','Einstein 管理中心':'Einstein workbench','本地状态 · 偏好可编辑 · 不自动启动组件':'Local status · Editable preferences · No automatic component launch','未读取':'Not loaded','项目':'Item','状态':'Status','说明':'Details','读取完成（仅状态）':'Loaded (status only)','读取失败，请手动刷新':'Read failed; refresh manually','状态已读取，外观应用失败':'Status loaded; appearance failed','正在读取本地状态…':'Reading local status…','刷新':'Refresh',
'Einstein | 界面偏好':'Einstein | Preferences','正在读取…':'Loading…','主题':'Theme','语言':'Language','缩放 (%)':'Scale (%)','主题和字号缩放随工作台刷新应用；语言暂仅保存。':'Appearance and language apply on refresh; reopen preferences to change its language.','已读取；修改后点击保存。':'Loaded; edit and click Save.','设置不可用，不会创建或覆盖数据库。':'Settings unavailable; no database will be created or overwritten.','保存成功，请重新读取后再编辑。':'Saved; reload before another edit.','其他操作已修改设置，请重新读取。':'Settings changed elsewhere; reload first.','未确认保存结果，请重新读取。':'Save outcome uncertain; reload first.','请输入 75–200 的整数。':'Enter an integer from 75 to 200.','正在保存…':'Saving…','重新读取':'Reload','保存':'Save'
}
_EN.update({
 '系统总览':'Overview','任务中心':'Task center','组件中心':'Component center','AI 中心':'AI center',
 '生态应用':'Ecosystem','备份迁移':'Backup and migration','系统设置':'System settings',
 '本地模型':'Local models','未探测':'Not probed','当前界面不发起推理':'This view does not invoke inference',
 'AI 调度':'AI scheduling','未连接':'Not connected','执行入口尚未接入界面':'Dispatch is not connected to this view',
 '统一协议 V0.1':'Shared contract V0.1','已纳入候选':'Included in candidate','兼容性不代表授权':'Compatibility is not authorization',
 '应用连接':'App connection','当前界面不建立应用通信':'This view does not connect apps',
 '备份与恢复':'Backup and restore','未执行':'Not invoked','当前界面不启动备份或恢复':'This view does not start backup or restore',
 '实际 NAS 验收尚未完成':'Actual NAS acceptance pending',
})
_EN.update({'检测本地模型':'Detect local models','已报告':'Reported','探测超时':'Probe timed out',
 '响应无效':'Invalid response','探测进程不可用':'Probe worker unavailable','正在探测':'Probing',
 '模型信息由服务声明，未经身份验证':'Provider declaration; identity unverified','摘要已报告':'Digest reported'})
_EN.update({'导出本地快照':'Export local snapshot','可显式导出未加密 SQLite 快照':'Explicit unencrypted SQLite export available',
 '仅导出 Einstein SQLite 状态；不含外部文件、组件或模型。':'Einstein SQLite state only; no external files, components or models.',
 '未加密。请选择独立、私有、本地目录。不会覆盖已有文件。':'Unencrypted. Choose a separate private local directory. Existing files will not be overwritten.',
 '尚未导出':'Not exported','已导出，请单独保存 SHA-256；尚未恢复或激活。':'Exported. Save SHA-256 separately; not restored or activated.',
 '导出未确认，请检查目标文件；不会自动重试。':'Export outcome unconfirmed. Check the destination; no automatic retry.',
 '确认导出未加密快照到所选私有目录？':'Export an unencrypted snapshot to the selected private directory?',
 '正在导出…':'Exporting…','选择位置并导出':'Choose destination and export'})
_EN.update({'启动管理':'Startup settings','仅保存偏好；尚未注册系统启动项，也不会启动后台服务。':'Preferences only; no OS login registration or background services.',
 '登录时启动桌面（偏好）':'Launch desktop at login (preference)','后台运行（偏好）':'Background operation (preference)',
 '偏好已保存；没有注册启动项。':'Preferences saved; no startup entry registered.',
 '操作未确认，请重新读取；不会自动重试。':'Outcome unconfirmed; reload first. No automatic retry.'})
_EN.update({
 "运行环境诊断": "Runtime diagnostic",
 "独立 Python 诊断版：不修改系统 Python，也不接管其他应用。": "Standalone Python diagnostic; no system Python or other app changes.",
 "请选择单独的私有测试目录；不要使用真实项目或现有程序目录。": "Select a separate private test folder; no actual projects or program folders.",
 "请选择目录": "Choose a directory",
 "选择目录": "Choose directory",
 "检测": "Inspect",
 "离线安装或修复": "Offline install or repair",
 "联网安装或修复": "Online install or repair",
 "目录已选择，尚未检测": "Directory selected; not inspected",
 "正在检测或维护…": "Inspecting or maintaining…",
 "允许从固定官方来源下载约 22–31 MB 的 Python 测试运行时并部署？": "Allow download and deployment of a pinned Python test runtime (about 22–31 MB) from the fixed official source?",
 "确认在所选独立测试目录执行检测或离线维护？": "Confirm inspection or offline maintenance in the selected separate test folder?",
 "测试目录尚未初始化": "Test store not initialized",
 "尚未部署": "Not deployed",
 "环境健康，可复用": "Healthy; reusable",
 "环境损坏": "Runtime damaged",
 "已部署或修复": "Deployed or repaired",
 "离线缓存不可用": "Offline cache unavailable",
 "目录不符合要求": "Directory rejected",
 "缓存需要检查": "Cache needs review",
 "环境保留数量已达上限": "Generation retention limit reached",
 "版本已撤销": "Version revoked",
 "部署测试失败，未启用新环境": "Deployment test failed; no new generation activated",
 "状态已变化，请重新检测": "State changed; inspect again",
 "结果未确认，请重新检测；不会自动重试。": "Outcome unconfirmed; inspect again. No automatic retry."
})
_EN.update({
 "存在未确认任务，暂停维护": "Unresolved maintenance; paused",
 "运行时版本已变化，请重新授权": "Runtime pin changed; renew authorization",
 "系统时间异常，暂停维护": "Clock regression; paused",
 "维护策略已读取": "Maintenance policy loaded",
 "维护策略已保存": "Maintenance policy saved",
 "维护策略未变化": "Policy unchanged",
 "自动维护已关闭": "Automatic maintenance disabled",
 "尚未到维护时间": "Not due yet",
 "策略版本达到上限": "Policy revision limit reached",
 "本窗口自动维护已开启": "Automatic maintenance active in this window",
 "本窗口自动维护已停止": "Automatic maintenance stopped",
 "停止本窗口自动维护": "Stop session maintenance",
 "开始本窗口自动维护": "Start session maintenance",
 "确认初始化或读取测试目录的维护策略？": "Initialize or load the maintenance policy for this test store?",
 "请输入 1–720 的整数小时。": "Enter 1–720 whole hours.",
 "保存固定版本的自动维护授权？联网模式允许下载；关闭窗口即停止本次会话调度。": "Save authorization for the pinned version? Online mode permits downloads. Closing the window stops session scheduling.",
 "自动维护策略": "Automatic maintenance policy",
 "维护模式（manual/offline/online）": "Maintenance mode (manual/offline/online)",
 "维护周期（小时）": "Interval (hours)",
 "读取或初始化策略": "Load or initialize policy",
 "保存策略": "Save policy"
})


def effective_language(value):
    # Preserve Chinese as the reference fallback until OS locale integration is reviewed.
    return 'en' if value=='en' else 'zh-CN'


def tr(text,language):
    return _EN.get(text,text) if effective_language(language)=='en' else text
