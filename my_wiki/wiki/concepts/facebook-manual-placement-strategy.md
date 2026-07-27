---
type: concept
title: Facebook 手动版位策略
created: 2026-07-09
updated: 2026-07-10
tags: [facebook-ads, placement-optimization, budget-control, placement, optimization]
related: [traffic-intent-purity, micro-budget-testing, audience-network, marketplace, budget-efficiency-optimization, facebook-default-setting-traps, audience-overlap-management]
sources: ["7595870734297556145_原文.md", "7631521776368065777_原文.md", "759587073429556145_原文.md"]
---

# Facebook 手动版位策略

## 概述
**Facebook 手动版位策略 (Manual Placement Strategy)** 是一种专为**小预算账户**、**高精准度需求**（如 B2B 获客）及**冷启动阶段**设计的广告投放控制方法。其核心理念是在广告组层级放弃系统默认的“[进阶赋能型版位](/wiki/concept/concepts/index.md.md) (Advantage+ Placements)"，转而由广告主手动勾选特定的展示位置。

该策略的核心目的是 **控制流量质量**、**优化预算分配** 以及 **提升线索质量**。通过主动剔除低质流量源，强制系统将预算集中在高意向区域，以提升预算使用效率和模型学习速度。

## 核心原则与逻辑
### 做减法与聚焦效应
在小预算场景下，预算的每一分钱都至关重要。默认的全版位投放往往会将预算分散到大量低质量场景中，导致模型学习失败。手动版位策略主张**“做减法”**，即通过收缩战场来集中火力。

### 策略逻辑：洗不干净更管用
根据实战经验，该策略遵循**“洗不干净往往更管用”**的逻辑（注：此处指通过手动收缩版位来集中火力，而非依赖系统自动分配）：
*   **小预算困境**: 预算有限时（如日预算 <$50），若开启所有版位，算法会将资金分散到低质流量中，导致无法在任何单一版位积累足够的转化信号，模型难以跑正。
*   **聚焦效应**: 通过手动关闭低质版位，强制系统将预算集中在 **Feed 流 (News Feed)** 和 **Stories/Reels** 等高意图区域。
*   **结果**: 虽然总曝光量下降，但流量的 **[意图纯度](/wiki/concept/traffic-intent-purity.md)** 大幅提升，有助于算法更快完成学习期，建立精准的转化模型。

## 版位选择策略
### 必须关闭的低质版位 (Negative Placement List)
根据实战经验，以下两个版位在小预算冷启动期间通常表现为 **低流量[意图纯度](/wiki/concept/concepts/index.md.md)**，建议默认关闭：

#### 1. Marketplace (Facebook 集市/市场)
*   **用户心态**: 用户进入 Marketplace 的主要目的是“淘二手”、寻找极致低价商品或进行价格比对，购物意图松散且价格敏感度极高。
*   **关闭理由**:
    *   **意图偏差**: 对全新正价商品或高客单价产品的购买意愿极低。
    *   **成本高昂**: 由于意图松散，导致转化成本 (CPA) 远高于其他版位。
    *   **风险**: 容易吸引非目标人群的无效点击，拉高转化成本。
    *   **适用性**: 除非专门售卖二手商品或极低价引流品，否则新品推广应避开此版位。

#### 2. Audience Network (受众网络)
*   **流量特征**: 广告展示在第三方 APP 和移动网站中。
*   **关闭理由**:
    *   **误触率高**: 用户在浏览内容时极易误点广告。
    *   **质量低下**: 用户意识到误触后会立即关闭，页面停留时间极短，跳出率极高。
    *   **预算浪费**: 产生的询盘或销售线索质量几乎为零，对于追求实效转化的账户，此版位往往是预算的黑洞。
    *   **零质量询盘**: 由此产生的线索几乎无转化价值，纯属预算浪费。

### 推荐保留的高意向版位
手动选择时，建议仅保留以下核心版位，并根据素材形式（图片或视频）进一步筛选具体的展示位置：
*   **Facebook Feed (信息流)**: 用户主动浏览，注意力集中。
*   **Facebook Stories / Reels**: 沉浸式体验，适合视频素材，互动率高。
*   **Instagram Feed / Stories / Reels**: 视觉导向强，适合种草和品牌建设。
*   **Messenger**: 适合直接引导私信咨询的场景。

## 适用场景与例外
### 推荐场景
*   **预算规模**: 日预算较低（如 <$50）的新账户。
*   **营销目标**: 以转化为目标（销售、潜在客户）、追求 ROI 的转化目标。
*   **业务类型**: 小预算测试、B2B 询盘获取、高客单价产品销售。
*   **阶段**: 需要快速验证素材和受众的冷启动阶段。

### 例外情况与边界
*   **大预算账户**: 当预算充足且模型成熟后，可尝试重新开启这些版位以扩大规模 (Scale)。
*   **品牌曝光目标**: 若目标是最大化触达人数而非即时转化（纯品牌曝光活动 Brand Awareness），Audience Network 可提供廉价曝光，此时不适用手动关闭策略。
*   **再营销 (Retargeting)**: 针对已访问网站的用户，Audience Network 可能具有较好的召回效果，此场景下可酌情开启。
*   **大规模推广**: 预算极其充足且需要最大化覆盖面的大规模推广不适用此策略。

## 操作步骤
1.  进入广告组层级设置。
2.  找到“版位 (Placements)"部分。
3.  选择 **手动版位 (Manual Placements)**。
4.  在平台列表中，取消勾选 `Marketplace` 和 `Audience Network`。
5.  保留 `Facebook Feed`, `Instagram Feed`, `Stories`, `Reels`, `Messenger` 等核心版位。
6.  根据素材形式（图片或视频），进一步筛选具体的展示位置（如仅保留 Feed 和 Stories）。

## 参考资料与关联概念
*   [小额预算测试法](/wiki/concept/micro-budget-testing.md)：手动版位策略是小额预算测试法的标准配置之一。
*   [流量意图纯度](/wiki/concept/traffic-intent-purity.md)：版位精简旨在提升流量意图纯度。
*   [budget-efficiency-optimization](/wiki/concept/budget-efficiency-optimization.md)：版位精简是提升预算效率的首要步骤。
*   [facebook-default-setting-traps](/wiki/concept/facebook-default-setting-traps.md)：默认开启所有版位被视为一种需要规避的陷阱。
*   audience-network
*   marketplace
*   [audience-overlap-management](/wiki/concept/audience-overlap-management.md)