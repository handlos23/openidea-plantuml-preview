# PlantUML Preview for OpenIDEA（中文说明）

PlantUML Preview 在 [OpenIDEA](https://openidea.sh/) 内渲染 PlantUML 图。在工具窗口编写源码，点击渲染，即可在旁边查看 SVG 图，无需离开 IDE。

英文为主要文档和默认界面语言；可在插件界面的语言下拉框切换中文，中文文档见 [README.zh-CN.md](README.zh-CN.md)。

## 功能亮点

- **专用编辑区**：在右侧工具窗口编辑 PlantUML 源码。
- **模板库**：一键插入时序图、类图、用例图、活动图、组件图、状态图、ER 图、甘特图、思维导图、时序波形、JSON、部署图等 12 种示例。
- **链接导入**：粘贴 PlantUML `~h` 分享链接即可还原源码；解码完全在本地完成，不需要额外权限。
- **SVG 渲染**：支持时序图、类图、用例图、活动图、组件图、状态图等多种 PlantUML 图。
- **预览缩放**：支持 25%–400% 缩放，一键复位。
- **语法速查**：折叠面板列出常用 PlantUML 语法。
- **自动渲染**：可选，停止输入 800 毫秒后自动渲染（默认关闭）。
- **本地保存**：源码保存在 OpenIDEA 本地插件存储中，重启 IDE 后仍可恢复。
- **复制功能**：复制 PlantUML 源码、渲染后的 SVG 标记，或可分享的 PlantUML 服务链接。
- **中英界面**：在一个窗口内切换英文和中文。
- **键盘快捷键**：`Ctrl+Enter`（macOS 为 `Cmd+Enter`）渲染当前源码。

## 安装

### 从插件市场安装

1. 打开 **Settings › Plugins › Marketplace**。
2. 搜索 **PlantUML Preview**。
3. 点击 **Install**，审核并允许插件所需权限。
4. 在右侧工具窗口打开 **PlantUML Preview**，或运行 **Tools › PlantUML Preview: Open**。

### 从安装包安装（本地测试）

1. 构建或获取 `handlos23.plantuml-preview-0.2.0.oiplugin`。
2. 打开 **Settings › Plugins**。
3. 点击齿轮菜单，选择 **Install Plugin from Package File…**。
4. 选择安装包并审核权限。
5. 按上述方式打开工具窗口。

### 从源码目录链接

```bash
openidea-plugin link /path/to/openidea-plantuml-preview
```

重新构建后，在 **Settings › Plugins** 的插件详情页点击 **Reload from Disk**。

## 快速开始

1. 打开 **Tools › PlantUML Preview: Open**。
2. 输入 PlantUML 源码，例如：

   ```plantuml
   @startuml
   Alice -> Bob: 你好
   Bob --> Alice: 再见
   @enduml
   ```

3. 点击 **Render**（或按 `Ctrl+Enter` / `Cmd+Enter`），图表会显示在编辑区下方。
4. 不熟悉语法时，在 **Template** 中选择一种图表并点击 **Insert**。
5. 在导入框粘贴 PlantUML `~h` 分享链接，点击 **Import link** 即可还原源码。
6. 用缩放按钮查看细节，展开 **Quick syntax** 查看常用语法，通过 **Copy source** / **Copy SVG** / **Copy link** 分享。
7. 点击 **Save** 将源码保存到本机；需要边写边看时可勾选 **Auto-render**。

## 权限与数据处理

PlantUML Preview 仅申请以下权限：

| 权限 | 用途 |
| --- | --- |
| `storage` | 将源码保存在本地插件存储中，重启 IDE 后仍可恢复。 |
| `net:www.plantuml.com` | 将十六进制编码的源码通过 HTTPS 发送到公共 PlantUML 渲染服务，并读取返回的 SVG。 |
| `clipboard` | 「复制 SVG」「复制链接」通过宿主剪贴板接口写入。Web 视图的 permissions policy 会拦截 `navigator.clipboard`，因此页面把复制交给宿主完成。 |

插件**不**申请项目文件、编辑器、进程执行、数据库或版本控制权限，不读取项目文件或编辑器内容，也不执行本地命令。

**数据披露说明**：你选择渲染的 PlantUML 源码会被发送到第三方公共服务 `www.plantuml.com`。请勿渲染包含密钥、凭据或不允许发送到该服务的内部数据。插件只记录操作名称；源码不会写入日志，也不会在错误消息中回显。

## 开发

需要 Rust（含 `wasm32-wasip2` 目标）与 OpenIDEA CLI。

```bash
cargo fmt --check
cargo check
cargo clippy --all-targets
cargo test
openidea-plugin check .
openidea-plugin build
```

签名发布与社区仓库登记步骤见 [docs/PUBLISHING.md](docs/PUBLISHING.md)。

## 许可证

MIT，见 [LICENSE](LICENSE)。
