# 📡 Omni Info Pulse｜全维度 17 类实时信息抓取、AI 精炼与双机推送系统

专为 **红米 K70（HyperOS）** 与 **iPhone 16 Pro（iOS）** 打造的新一代个人情报与成长系统：**零第三方 Python 依赖**，已内置 **全链路实时自动刷新**：
- **前端 PWA / 双机阅读页**：默认 **每 30 秒静默自动刷新**（可在设置切换 15 秒 / 30 秒 / 1 分钟 / 3 分钟），连接自建服务器自动升级为 **SSE 毫秒级实时推送**，切后台自动省电暂停、切回前台秒刷新；
- **云端零服务器抓取（GitHub Actions）**：每 **5 分钟** 自动巡检突发并刷新 GitHub Pages；
- **自有云服务器 / Docker**：默认每 **1 分钟** 高频抓取并经由 `/api/stream` 实时广播；
- **全球信息搜集 + 自动翻译成中文**：已直连欧美/日/中东/国际科研 **19 大全球权威信源**（BBC World、卫报、纽约时报、半岛电视台、德国之声、France 24、日本 NHK、CNBC、金融时报、经济学人、TechCrunch、The Verge、MIT 科技评论、Hacker News、Nature、ScienceDaily、NASA、WHO、Aeon），支持 **Gemini/DeepSeek AI 翻译 → 免 Key 自动翻译兜底 + SQLite 译文缓存**，全量自动转成流畅简体中文并保留外文原文对照；
- **红米 K70 专属 APK**：后台默认每 **1 分钟** 监测重大突发并自动驱动前台无感刷新。

---

## 一、全覆盖 17 大内容板块

| 编号 | 分类 | 数据来源与内容形态 | 推送策略 |
| :-: | :--- | :--- | :--- |
| 1 | 📺 **央视新闻** | 央视官方 7 频道实时接口（要闻/国内/国际） | 重大突发实时推 + 07:30 早报 |
| 2 | ⚡ **必备技能与重大消息** | 全网 P0 突发雷达（央视/华尔街见闻/东方财富/国务院）+ 少数派/急救/防骗/AI技能 | **P0 重大事件秒级突破推送** + 12:30 午报 |
| 3 | 🏠 **日常生活常识** | 央视民生 + 饮食/安全/消费避坑/数码保养精编库 + AI 每日生成 | 12:30 午报 |
| 4 | 🌿 **中医知识与养生** | 央视健康 + **自动联动当日二十四节气** + 经络穴位/食疗/内经解读 | 07:30 早报 |
| 5 | 📈 **时事新闻·干货·金融经济** | 华尔街见闻 7×24 + 东方财富全球电报 + 央视财经 + BBC 中文 | 重大突发实时推 + 07:30 早报 |
| 6 | 🚀 **商业逻辑·科技前沿·文化常识** | 36氪 + 虎嗅 + IT之家 + 商业模式与通识文化精炼 | 12:30 午报 |
| 7 | 🤝 **人情处事** | 职场/社交分寸感、待人接物案例拆解（知识库 + AI） | 21:00 晚报 |
| 8 | ♟️ **社会规则** | 激励机制、博弈规律、社会底层逻辑与防坑认知 | 21:00 晚报 |
| 9 | 🏛️ **政治风向** | **中国政府网国务院最新政策官方 JSON** + 央视国内要闻 | 重大政策实时推 + 07:30 早报 |
| 10 | 🧠 **心理学与教育学知识** | 通用经典教材理论（普通/社会/发展心理学、教育学基础）与日常实操 | 12:30 午报 |
| 11 | 🧩 **逻辑思维** | 第一性原理、二阶思维、逻辑谬误识别与决策模型 | 07:30 早报 |
| 12 | 📔 **记录生活** | 每日 3 个微日记灵感提问 + **手机端内置私人日记本（支持红米 K70 ↔ iPhone 16 Pro 云同步与导出 Markdown）** | 21:00 晚间复盘提醒 |
| 13 | ✒️ **优美文字** | 古今名家散文金句、宋词赏析与写作意象拆解 | 21:00 晚报 |
| 14 | 🔤 **英语考本与实用知识** | 核心词根词缀、经典语法辨析、地道场景表达与外刊长难句 | 07:30 早报 |
| 15 | 🔬 **科普知识** | 央视科技 + 物理/天文/脑科学日常原理解密 | 12:30 午报 |
| 16 | 🗣️ **语言表达** | 低情商 vs 高情商话术对比、PREP 汇报与拒绝艺术 | 21:00 晚报 |
| 17 | 🌊 **情绪管理** | CBT 认知重构、90 秒生理叹息减压、课题分离与边界感 | 21:00 晚报 |

---

## 二、手机端 3 分钟快速配置（红米 K70 + iPhone 16 Pro）

### 1. 开启 GitHub Pages（获得免费 HTTPS 手机端阅读器）
1. 进入本仓库 **Settings → Pages**；
2. **Source** 选择 `Deploy from a branch`，分支选 `main`，目录选 `/docs`，点击 **Save**；
3. 1 分钟后即可通过 `https://gdc0069.github.io/omni-info-pulse/` 访问手机端阅读器。

### 2. iPhone 16 Pro 配置（Bark 原生锁屏秒推 + 桌面 PWA App）
1. **秒级锁屏推送（Bark）**：
   - 在 App Store 免费下载开源工具 **Bark**；
   - 打开 Bark 复制你的专属推送链接（形如 `https://api.day.app/xxxxxxxx`）；
   - 将它填入 GitHub 仓库 **Settings → Secrets and variables → Actions → New repository secret**，名称填 `BARK_URL`。
   - 收到重大突发推送时，点击锁屏通知会直接跳转到阅读器对应全文卡片！
2. **添加到主屏幕（原生全屏 App 体验）**：
   - 用 iPhone Safari 打开 `https://gdc0069.github.io/omni-info-pulse/`；
   - 点底部 **分享按钮 → 添加到主屏幕**，即可像原生 App 一样全屏阅读 17 大分类与写「记录生活」日记。

### 3. 红米 K70 配置（专属轻量 APK + 多通道保底推送）
你可以任选或同时启用以下推送方式，确保 HyperOS 锁屏秒达、绝不漏消息：
- **方式 A（推荐，原生专属 App）**：在仓库 **Actions → Build Redmi K70 Android APK → Artifacts** 下载 `OmniInfoPulse-K70.apk` 直接安装到红米 K70；
  - 打开 App 授予通知权限，按提示把本 App 在澎湃 OS 设为「**自启动 + 省电策略无限制**」，内置后台守护会自动监测 P0/P1 突发消息并弹出原生高优通知！
- **方式 B（ntfy 开源实时推送）**：在红米 K70 装 `ntfy` App，订阅一个自定义随机主题名（如 `omni-k70-你的随机串`），将该主题名填入 GitHub Secret `NTFY_TOPIC`。
- **方式 C（微信零杀后台推送）**：申请 [PushPlus](https://www.pushplus.plus/) Token 或 Server酱 Key，填入 `PUSHPLUS_TOKEN` / `SERVERCHAN_KEY`，直接推送到微信服务号（红米 HyperOS 100% 不杀微信！）。
- **方式 D（飞书 / 企业微信 / 钉钉机器人）**：填入对应 `FEISHU_WEBHOOK` / `WECOM_WEBHOOK` / `DINGTALK_WEBHOOK`。

### 4. 配置 AI 精炼引擎（强烈推荐，免费额度即可）
在 GitHub Secrets（或服务器 `.env`）填入以下任意一个或两个：
- `GEMINI_API_KEY`（严格优先，默认 `gemini-2.5-flash`）
- `DEEPSEEK_API_KEY`（当 Gemini 限流或异常时自动无感切换兜底）
- *不填任何 Key 也能 100% 正常运行（自动使用实时新闻抓取 + 规则重要度评级 + 内置 17 类精选知识库）。*

### 5. 一键验证推送是否打通
进入仓库 **Actions → Real-Time Collect & Dual-Phone Push → Run workflow**，选择 `mode = test-push`，红米 K70 和 iPhone 16 Pro 几秒内就会同时收到测试通知！

---

## 三、「12. 记录生活」双机加密同步说明
你的私人生活日记**绝不会提交到公开仓库**，提供两种安全同步方式（在页面右上角 ⚙️ **设置** 中配置）：
1. **零服务器模式（推荐）**：填写你自己的 GitHub Personal Access Token（仅勾选 `gist` 权限），首次点 **☁️ 同步** 会自动创建一个 **Private（私密）Gist**；把生成的 Gist ID 和同一个 Token 填到另一台手机，即可在红米 K70 和 iPhone 16 Pro 之间自由同步！
2. **自建云服务器模式**：在 `.env` 中设置 `JOURNAL_SYNC_TOKEN=你的强密码`，双机直接通过 `http://你的服务器IP:8787` 打开网页并在设置填入该口令，日记存储在你自己的 SQLite 数据库中。

---

## 四、模式二：云服务器 / Docker 真·分钟级实时监控部署（可选）
如果你有自己的 Linux 主机（如免费 GCP `e2-micro` 或国内轻量云），想实现 **1～3 分钟级** 突发新闻监控与私有同步后端：

### 方式 1：Linux 一键安装（systemd 守护进程，内存仅 ~25MB）
```bash
git clone https://github.com/gdc0069/omni-info-pulse.git
cd omni-info-pulse
cp .env.example .env
nano .env                     # 填入 BARK_URL / NTFY_TOPIC / GEMINI_API_KEY 等
chmod +x deploy/setup_linux.sh
./deploy/setup_linux.sh
```

### 方式 2：Docker Compose 一键启动
```bash
cp .env.example .env
nano .env
docker compose up -d --build
```

启动后手机直接访问 `http://<服务器IP>:8787`，也可把该地址填进红米 K70 专属 APK 的右上角 `⚙️ 推送` 设置里。
