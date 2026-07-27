---
type: methodology
title: Facebook [公共主页](/wiki/concept/facebook-page.md)健康度诊断 SOP
created: 2026-07-07
updated: 2026-07-07
tags: [facebook, troubleshooting, sop, page-health]
related: [page-recommendation-status, page-security-hardening, dtc-ad-launch-sop, facebook-ads-manager]
sources: ["7622131578063606449_原文.md"]
---

# Facebook [公共主页](/wiki/concept/facebook-page.md)健康度诊断 SOP

本标准作业程序 (SOP) 旨在解决 Facebook 广告“没效果”、“跑不动”或“成本异常高”的疑难杂症。基于 **[资产层级理论](/wiki/concept/asset-hierarchy-theory.md)**，本流程强调在优化任何广告战术（如定向、素材、出价）之前，必须首先排除 **[公共主页](/wiki/entity/facebook-page.md)** 底层状态异常的可能性。

## 适用场景
- 新广告账户冷启动失败，曝光量极低。
- 老广告账户突然效果下滑，CPM 飙升。
- 广告显示“正在学习”但长期无转化。
- 怀疑遭遇隐性限流或算法降权。

## 操作步骤

### Step 1: 进入诊断入口
1.  登录 Facebook，切换至目标 **公共主页** 身份。
2.  进入 **公共主页管理页面 (Meta Business Suite 或 Classic Page View)**。
3.  点击左侧菜单栏的 **设置 (Settings)**。
4.  选择 **公共主页设置 (Page Settings)**。

### Step 2: 执行双项核心检查
在此界面，必须严格核查以下两项指标，**任意一项异常即判定为“主页不健康”，需立即停止广告优化并转为资产修复**。

#### 检查项 A：违规记录 (Violations)
- **操作**：查看 **主页质量 (Page Quality)** 或 **违规记录** 板块。
- **判断标准**：
    - ✅ **正常**：无任何红色警告，或历史违规已完全解决且超过观察期。
    - ❌ **异常**：存在“未解决”的违规，或近期（30 天内）有严重违规记录（即使已申诉）。
- **后果**：违规记录会直接降低主页权重，导致广告竞争力下降。
- **行动**：若有未解决违规，立即发起申诉；若已解决但效果仍差，建议暂停投放，养号观察 1-2 周。

#### 检查项 B：推荐状态 (Recommendation Status)
- **操作**：在设置中找到 **公共主页推荐 (Page Recommendations)** 选项。
- **判断标准**：
    - ✅ **正常**：显示 **“符合推荐资格” (Eligible for Recommendations)**。
    - ❌ **异常**：显示 **“不符合推荐资格” (Not Eligible)** 或被限制推荐。
- **后果**：这是致命状态。意味着广告无法触达非粉丝用户，流量分发渠道被物理切断。无论出价多高，广告都无法获得有效曝光。
- **行动**：
    1.  点击查看详情，阅读具体违规原因（如发布虚假新闻、诱导互动等）。
    2.  立即删除或整改相关违规内容。
    3.  提交复审请求。
    4.  **严禁** 在状态恢复前继续投放广告，否则只会加速预算消耗而无产出。

### Step 3: 决策分支
- **若两项均正常**：排除主页状态问题，转入常规优化流程（检查 [细分定位](/wiki/concept/detailed-targeting.md)、[素材多样性](/wiki/concept/flexible-creative-optimization.md)、[转化位置](/wiki/concept/conversion-location.md) 等）。
- **若任意一项异常**：
    1.  **立即熔断**：暂停所有相关广告系列，避免无效消耗。
    2.  **资产修复**：专注于解决违规和恢复推荐状态。
    3.  **重新预热**：状态恢复后，不要立即大预算投放，应先通过 [互动优先冷启动](/wiki/concept/engagement-first-cold-start.md) 积累正向信号，再逐步恢复广告。

## 关联检查
本 SOP 应与 [公共主页安全加固](/wiki/concept/page-security-hardening.md) 配合使用。在确认“推荐状态”正常的同时，也需确保：
- 已开启 **[多重管理员机制](/wiki/concept/multi-admin-redundancy.md)**。
- 已设置 **[负面关键词评论过滤](/wiki/concept/negative-keyword-filtering.md)**。
- 已锁定 **[发帖权限](/wiki/concept/posting-permission-lockdown.md)**。

只有当“安全防御”与“分发权限”双重达标时，公共主页才具备承载广告流量的资格。