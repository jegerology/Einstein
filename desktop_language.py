"""Local UI language mapping; no OS locale changes or external translations."""
_EN={
'可用':'Available','不可用':'Unavailable','部分异常':'Partial failure','未请求':'Not requested','清单无效':'Invalid registry',
'文件已校验，运行健康未验证':'Bytes verified; runtime untested','未激活':'Inactive','策略阻止':'Blocked by policy','策略无效':'Invalid policy','状态无效':'Invalid state','状态不可用':'State unavailable','文件损坏':'Invalid artifact','文件缺失':'Missing artifact','文件不可用':'Artifact unavailable','已领取':'Claimed','结果未知':'Unknown outcome','成功':'Succeeded','失败':'Failed','未知状态':'Unknown status',
'核心':'Core','基础状态，不代表生产验收':'Basic status, not production acceptance','设置':'Settings','任务历史':'Task history','组件':'Components','界面偏好':'Preferences','任务 / ':'Task / ','组件 / ':'Component / ','记录槽位 ':'Record slot ',
'Einstein | 本地管理中心':'Einstein | Local workbench','Einstein 管理中心':'Einstein workbench','本地状态 · 偏好可编辑 · 不自动启动组件':'Local status · Editable preferences · No automatic component launch','未读取':'Not loaded','项目':'Item','状态':'Status','说明':'Details','读取完成（仅状态）':'Loaded (status only)','读取失败，请手动刷新':'Read failed; refresh manually','状态已读取，外观应用失败':'Status loaded; appearance failed','正在读取本地状态…':'Reading local status…','刷新':'Refresh',
'Einstein | 界面偏好':'Einstein | Preferences','正在读取…':'Loading…','主题':'Theme','语言':'Language','缩放 (%)':'Scale (%)','主题和字号缩放随工作台刷新应用；语言暂仅保存。':'Appearance and language apply on refresh; reopen preferences to change its language.','已读取；修改后点击保存。':'Loaded; edit and click Save.','设置不可用，不会创建或覆盖数据库。':'Settings unavailable; no database will be created or overwritten.','保存成功，请重新读取后再编辑。':'Saved; reload before another edit.','其他操作已修改设置，请重新读取。':'Settings changed elsewhere; reload first.','未确认保存结果，请重新读取。':'Save outcome uncertain; reload first.','请输入 75–200 的整数。':'Enter an integer from 75 to 200.','正在保存…':'Saving…','重新读取':'Reload','保存':'Save'
}


def effective_language(value):
    # Preserve Chinese as the reference fallback until OS locale integration is reviewed.
    return 'en' if value=='en' else 'zh-CN'


def tr(text,language):
    return _EN.get(text,text) if effective_language(language)=='en' else text
