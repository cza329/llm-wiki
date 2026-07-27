---
type: concept
title: [即时表单](/wiki/concept/instant-form-compliance-requirements.md)合规要求
created: 2026-07-09
updated: 2026-07-10
tags: [facebook, compliance, ad-policy, instant-forms, policy]
related: [facebook-instant-form-filtering-strategy, default-setting-traps, facebook-page, instant-form-compliance-requirements, facebook-ads-manager]
sources: ["7646365108134462841_原文.md", "7615185628859459825_原文.md"]
---

# 即时表单合规要求

**即时表单合规要求** 指在 [Facebook](/wiki/concept/facebook-ads-manager.md) 广告中使用即时表单 (Instant Forms) 收集用户信息时，必须满足的平台审核规则与法律规范。正确配置此项是避免广告拒审的关键，未满足这些要求将直接导致广告无法发布或被拒审。

## 核心合规项：隐私政策链接

### 强制性与定义
[Facebook](/wiki/concept/facebook-ads-manager.md) 规定，所有收集用户数据的表单必须包含隐私政策说明，以告知用户数据将如何被使用。在表单创建的“隐私政策”步骤中，**[隐私政策链接 (Privacy Policy Link)](/wiki/concept/instant-form-compliance-requirements.md)** 为必填项，不可留空。系统会强制要求填写一个 URL 作为隐私政策链接。

### 配置步骤
1.  在表单编辑界面找到 **“隐私政策 (Privacy Policy)"** 板块。
2.  点击 **“添加链接”**。
3.  输入独立站网址 **或** 公共主页网址。
4.  保存并发布。

### 标准方案与替代方案
*   **标准方案**：拥有独立站的企业，应填写网站上专门的隐私政策页面 URL。
*   **替代方案**：对于没有独立站的广告主（如纯社交电商、初创 B2B、SOHO 外贸人或处于建站初期的广告主），允许填写 **[Facebook 公共主页](/wiki/concept/facebook-page.md) (Page)** 的链接作为替代。
    *   **操作逻辑**：公共主页本身包含“关于”信息及平台通用的服务条款，被视为一种合规的实体存在证明。
    *   **合规提示**：虽然公共主页链接可作为临时替代，但长期运营仍建议部署独立的隐私政策页面以符合更严格的法律合规性（如 GDPR）。

## 其他设置与最佳实践

### 数据使用说明
在表单的“简介与问候语”部分，虽非技术必填，但建议在文案中简要说明收集数据的用途（如“用于为您提供报价”），以提升用户信任并符合透明度原则。

### 用户同意机制
*   **默认机制**：表单提交本身即视为用户同意接收后续联系。
*   **跳转设置**：在“结束页面”设置 WhatsApp 或其他通讯工具跳转时，需确保用户已勾选同意接收消息的选项（如有）。

### 表单可见性
虽非合规问题，但若未将表单分享设置为“开放”，即便合规也无法正常获客。

## 常见拒审原因与错误
1.  **隐私政策链接为空**：导致无法发布表单。
2.  **链接无效或不合规**：
    *   链接指向无效页面（404）。
    *   链接与业务完全无关的页面。
    *   链接无法打开或非 HTTPS 协议可能导致审核失败。
3.  **内容违规**：表单内容包含误导性承诺或违规诱导。
4.  **可见性设置错误**：表单未设置为开放导致无法获客（非拒审但影响效果）。

## 关联概念
*   [Facebook 即时表单筛选策略](/wiki/concept/facebook-instant-form-filtering-strategy.md)：合规是筛选策略生效的前提。
*   [facebook-page](/wiki/entity/facebook-page.md)：作为合规链接的替代载体。
*   [Google Ads 默认设置陷阱](/wiki/concept/default-setting-traps.md)：类比 FB 中的默认限制模式，合规设置也常因疏忽而遗漏。
*   [instant-form-compliance-requirements](/wiki/concept/instant-form-compliance-requirements.md)：相关合规要求索引。
*   [facebook-ads-manager](/wiki/entity/facebook-ads-manager.md)：表单配置的管理后台。