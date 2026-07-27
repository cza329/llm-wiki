---
type: concept
title: 公共主页健康度诊断
created: 2026-07-09
updated: 2026-07-10
tags: [facebook, diagnostics, page-management, troubleshooting, maintenance, sop]
related: [page-recommendation-status, page-security-hardening, page-initialization-security-sop, [facebook-ad-troubleshooting](/wiki/concept/facebook-ad-troubleshooting.md), [facebook-page](/wiki/concept/[facebook-page](/wiki/concept/facebook-page.md).md), [facebook-page-initialization-security-checklist](/wiki/concept/[facebook-page-initialization-security-checklist](/wiki/concept/facebook-page-initialization-security-checklist.md).md), [ad-trust-closed-loop](/wiki/concept/[ad-trust-closed-loop](/wiki/concept/ad-trust-closed-loop.md).md), [ad-performance-root-cause-page-health](/wiki/concept/[ad-performance-root-cause-page-health](/wiki/concept/ad-performance-root-cause-page-health.md).md)]
sources: ["7622131578063606449_原文.md", "7622965271079719409_原文.md"]
---

# 公共主页健康度诊断 (Page Health Diagnostics)

## 定义
**公共主页健康度诊断** 是指在 Facebook 广告投放前或效果出现异常波动时，对 Facebook 公共主页 的合规性与算法友好度进行的系统性检查过程。该概念确立了 **“先修路后跑车”** 的核心运维思维：如果作为基础设施的主页健康状态受损，任何上层的广告素材优化、受众定向调整或出价策略都将失效。

诊断场景涵盖：
*   ** preventative (预防性)**：广告投放前，作为 [facebook-page-initialization-security-checklist](/wiki/concept/facebook-page-initialization-security-checklist.md) 的最终确认步骤。
*   **Reactive (反应性)**：当广告效果出现异常（如高花费低转化、无法消耗预算、触达率极低）时，优先对承载广告的公共主页进行的双重验证机制。

## 核心诊断维度 (诊断双支柱)
健康度诊断包含两个具有“一票否决”权的关键指标，需在 `公共主页设置` 中进行核查。这两个维度不可替代，共同决定了主页的算法权重与流量获取能力。

### 1. 违规记录 (Violation Records)
*   **定义**：指公共主页因发布违规内容、涉及版权投诉或违反社区准则而留下的历史污点。检查公共主页近期是否触犯了 Facebook 社区准则或广告政策，确认是否存在未处理的政策违规。
*   **判定标准与操作**：
    *   进入 `设置` -> `公共主页设置` -> `公共主页状态`。
    *   查看是否存在红色警告或未申诉的违规项。
    *   在“公共主页设置”中查看状态面板，确保无红色警示或未解决的违规项。
*   **风险与影响**：
    *   违规记录会直接触发风控机制，限制广告账户功能及主页分发权重。
    *   直接降低主页的整体权重（Quality Score），导致关联广告账户的审核变严、分发受限，甚至直接封禁广告功能。
    *   导致系统减少对该主页下所有内容的分发优先级，进而推高广告成本。

### 2. 推荐状态 (Recommendation Status / Eligibility)
*   **定义**：Facebook 系统赋予公共主页的一种隐性属性（隐性评级机制），决定其内容（含付费广告）是否有资格被算法推荐给非粉丝的广泛受众（即进入公域流量池）。若关闭，主页将失去通过算法探索新受众的能力。
*   **判定标准与操作**：
    *   进入 `设置` -> `公共主页设置` -> `公共主页推荐`。
    *   确认状态是否为 **“可推荐” (Eligible for recommendations)**。
    *   在设置中明确查看“推荐资格”指示器，必须为“符合资格”。
*   **风险与影响**：
    *   **流量锁定**：若处于“不可推荐”状态，广告将无法获得公域流量，导致“有预算无曝光”。流量池被锁定在现有粉丝范围内。
    *   **成本与效果**：对于依赖扩量和冷启动的广告而言，失去推荐状态意味着无法利用算法的自动扩展能力（Lookalike/Broad Targeting），直接导致广告无法起量、CPM 异常高昂或 CPA 飙升。
    *   这是许多“广告没效果”案例的根本原因。

## 诊断时机与排查优先级
本诊断方法确立了 **“资产健康优先于广告优化”** 的原则。在执行复杂的 [微观地理定位](/wiki/concept/micro-geo-targeting-strategy.md) 或 [灵活素材优化](/wiki/concept/flexible-creative-optimization.md) 之前，必须先排除主页健康度问题。如果上述两项指标任一异常，任何广告层级的调整都将是无效的。

具体执行时机包括：
*   **投流前**：作为 [公共主页初始化安全 SOP](/wiki/concept/page-initialization-security-sop.md) 或 [facebook-page-initialization-security-checklist](/wiki/concept/facebook-page-initialization-security-checklist.md) 的最终确认步骤。
*   **效果下滑时**：当 CTR 正常但曝光量骤减，或 CPM 异常升高时，优先执行此诊断而非盲目更换素材。
*   **账户解封后**：恢复投放前必须确认健康度已完全恢复。
*   **遇到瓶颈时**：当遇到广告效果瓶颈时，请严格按 SOP 执行，而非盲目优化广告组。

## 标准排查流程 (SOP)
当遇到广告效果瓶颈或进行投前检查时，请严格按以下顺序执行：

1.  **暂停盲目优化**：停止调整广告组的出价、预算或频繁更换素材。
2.  **进入诊断入口**：登录 Facebook，进入受影响的公共主页，点击 `设置` (Settings)，选择 `公共主页设置` (Page Settings)。
3.  **执行双重检查**：
    *   检查 **违规记录**：若有，立即执行申诉流程或等待处罚期结束。
    *   检查 **推荐状态**：若显示不可推荐，需根据系统提示整改内容或提交复审申请。
4.  **决策分支**：
    *   **若两项均正常**：排除主页因素，转而深入分析广告素材相关性、落地页体验或受众定向问题。
    *   **若任一项异常**：集中资源修复主页健康度。在状态恢复前，继续投放广告通常被视为无效消耗。

## 战略意义与常见误区
该概念纠正了新手常犯的“归因错误”——即在广告组层级（定向、出价、素材）寻找原因，而忽视了资产层级的硬性限制。

*   **常见误区**：许多新手广告主倾向于在广告层级寻找问题（如认为出价太低或素材不够吸引人），而忽视了底层资产的“健康状况”。
*   **核心洞察**：**主页健康度是广告生效的前提条件**，而非可选项。它是 **[ad-trust-closed-loop](/wiki/concept/ad-trust-closed-loop.md)** 能够运转的物理基础。
*   **根因分析**：强调广告效果根因往往在于主页而非广告设置的洞察，参考 [ad-performance-root-cause-page-health](/wiki/finding/ad-performance-root-cause-page-health.md)。

## 关联概念
*   [公共主页推荐状态](/wiki/concept/page-recommendation-status.md)：详细解释该状态的算法意义及恢复方法。
*   [公共主页安全加固](/wiki/concept/page-security-hardening.md)：侧重于预防性的防御设置。
*   [公共主页初始化安全 SOP](/wiki/concept/page-initialization-security-sop.md)：侧重于投前的静态配置，而本概念侧重于运营期的动态监测。
*   [facebook-page-initialization-security-checklist](/wiki/concept/facebook-page-initialization-security-checklist.md)：在投流前执行此清单可预防健康度问题的发生。
*   facebook-ad-troubleshooting： broader context for ad troubleshooting.
*   [facebook-page](/wiki/entity/facebook-page.md)：基础实体概念。