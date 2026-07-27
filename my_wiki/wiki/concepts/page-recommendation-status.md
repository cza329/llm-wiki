---
type: concept
title: 公共主页推荐状态
created: 2026-07-07
updated: 2026-07-10
tags: [facebook, algorithm, distribution, page-health, reach, eligibility]
related: [page-security-hardening, asset-hierarchy-theory, algorithmic-geo-expansion-bias, facebook-page, [page-health-diagnostics](/wiki/concept/page-health-diagnostics.md), broad-targeting, [ad-arrival-rate](/wiki/concept/[ad-arrival-rate](/wiki/concept/ad-arrival-rate.md).md), lookalike-audience-consolidation, dtc-ad-launch-sop]
sources: ["7622131578063606449_原文.md"]
---

# 公共主页推荐状态 (Page Recommendation Status)

**公共主页推荐状态** 是 Facebook 平台赋予每个公共主页的一种系统级属性，也是算法对公共主页内容分发权限的一种系统性判定指标（隐性评级）。它用于标识该主页的内容（包括自然贴文和付费广告）是否被允许由算法分发给更广泛的非粉丝受众。

## 核心定义与状态

该状态是广告流量分发的"总开关"。即使广告账户资金充足、定向精准、素材优质，如果关联的 [Facebook 公共主页](/wiki/concept/facebook-page.md) 处于"不可推荐"状态，算法会在底层主动拦截流量。

- **可推荐 (Eligible)**：
    - 主页处于健康状态，算法允许将其内容分发给更广泛的潜在受众。
    - 这是广告投放生效的必要前提。算法会将主页内容纳入更广泛的推荐池，允许其突破现有的社交图谱，触达潜在的陌生受众。
- **不可推荐 (Not Eligible / Restricted)**：
    - 主页因违反社区准则、发布低质内容或被系统标记为高风险，而被算法施加了隐性限流惩罚。
    - 系统会将主页内容限制在现有粉丝或极小的范围内。此时，内容仅能触达现有粉丝，无法通过广告或自然推荐获取新流量。

## 机制与影响

根据 [资产层级理论](/wiki/concept/asset-hierarchy-theory.md)，公共主页是承载信任与流量的核心容器。推荐状态直接决定了广告系统的 **流量阀门** 开合程度。若开关关闭，后续的方向控制便无从谈起。

### 对广告策略的具体影响
- **流量阻断**：若主页不可推荐，Facebook 广告系统将拒绝向冷受众（Cold Audience）展示基于该主页的广告。这意味着 [通投策略](/wiki/concept/broad-targeting.md) 失效，[相似受众](/wiki/concept/lookalike-audience-consolidation.md) 无法扩展，广告只能在小范围的粉丝池中空转。
- **曝光量极低**：广告无法进入竞价池或赢得展示机会。
- **权重降级与 CPM 升高**：即使广告勉强展示，由于主页权重低，其 **质量得分 (Quality Score)** 会被系统性压低。由于可分发人群被强制缩小，竞争成本上升，导致 CPM（千次展示成本）飙升，竞争力远低于健康主页。
- **转化停滞**：缺乏足够的流量入口，后续转化无从谈起。
- **预算消耗异常**：关于广告预算消耗的表现，存在两种观测记录：
    - 原有版本记录指出：广告也能创建和扣费，但无法获得曝光。
    - 新生成版本补充指出：算法会因主页"不可推荐"而拒绝执行扩展，导致广告展现量极低或完全无法消耗预算。

## 与其他概念的区别

### 与"封禁"的区别
许多广告主容易混淆 **账号/主页封禁 (Disabled/Banned)** 与 **推荐限制 (Recommendation Restriction)**：
- **封禁**：是显性的"死刑"，主页完全无法访问，广告账户关联资产失效。
- **推荐限制**：是隐性的"软禁"。主页依然存活，后台功能正常，但 **无法获得曝光**。这种状态更具迷惑性，常导致广告主误判为"素材差"或"定向错"，从而在无效优化中浪费大量预算。

### 与[算法地域扩展偏差](/wiki/concept/algorithmic-geo-expansion-bias.md)的区别
关于与 [算法地域扩展偏差](/wiki/concept/algorithmic-geo-expansion-bias.md) 的关系，存在以下两种视角描述：
- **视角一（原有版本）**：两者互为表里。推荐状态是算法扩展的"开关"，地域扩展偏差是扩展过程中的"方向控制"。若开关关闭，方向控制便无从谈起。
- **视角二（新生成版本）**：后者是算法在地域上的过度扩展，而推荐状态限制是全域性的分发禁令。

### 与广告到达率的区别
- 区别于 [ad-arrival-rate](/wiki/concept/ad-arrival-rate.md)：到达率关注点击后的加载情况，推荐状态关注点击前的展示机会。

## 触发限制的原因

虽然具体算法未公开，但通常导致推荐状态关闭的原因包括：
- **严重违规记录**：违反社区准则或广告政策（如虚假宣传、禁售品、骚扰行为）。
- **用户举报激增**：短时间内收到大量用户对该主页内容或广告的负面反馈。
- **低质内容标记**：发布大量被系统判定为"诱骗互动"、"低质量"、"诱导互动"或"虚假新闻"的内容。

## 诊断与检查

在 Facebook 公共主页管理后台，按以下路径查看：
1.  进入 **设置 (Settings)** 或公共主页管理页面。
2.  选择 **公共主页设置 (Page Settings)**。
3.  查找 **公共主页推荐 (Page Recommendations)** 或 **公共主页状态/推荐状态** 板块。
4.  确认状态显示为 **"符合推荐资格"**。若显示不符合，通常会附带具体原因（如发布误导性内容、骚扰行为等）。

该状态不仅影响自然帖子的触及率，更直接制约 [通投策略](/wiki/concept/broad-targeting.md) 的有效性。如果此状态异常，试图通过通投来让算法寻找人群的策略将彻底失效。

## 运营建议与修复策略

此概念是对 [公共主页安全加固](/wiki/concept/page-security-hardening.md) 体系的深化，从单纯的"防封号"延伸至"保分发"，确保资产不仅存在，而且具备商业变现能力。在執行 [独立站广告冷启动投放 SOP](/wiki/methodology/dtc-ad-launch-sop.md) 或进行故障排查时，必须将 **推荐状态检查** 与 **违规记录检查** 并列为 **前置必要条件**。建议将"推荐状态"纳入日常的 [公共主页健康度诊断](/wiki/concept/page-health-diagnostics.md) 流程。

1.  **投前审计**：在新账户启动广告前，务必确认主页处于"可推荐"状态。
2.  **故障首查**：当广告出现"有花费无转化"、"曝光量极低"或效果突然下滑且无明确外部原因时，第一时间检查此项，而非盲目调整出价或素材。应第一时间检查此状态是否由"正常"变为"受限"。
3.  **恢复策略**：
    - 若发现状态异常，需立即停止投放，根据系统提示整改内容或发起申诉。
    - 若有违规，需通过申诉流程解除限制。
    - 若状态不明，需停止激进投放，转为发布高质量原创内容以恢复权重。
    - 在状态恢复前，任何广告投入均被视为高风险浪费。
    - 参考 [page-health-diagnostics](/wiki/concept/page-health-diagnostics.md) 进行定期体检。