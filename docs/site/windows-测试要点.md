# Windows 免安装包测试要点

当前公开预发布版为 **v0.5.0rc3.dev9**，Windows 包名为 `OpenResiVent-0.5.0rc3.dev0-build-dev9-windows-x64.zip`；以发行页 `SHA256SUMS.txt` 为准核对摘要。程序内显示 `0.5.0rc3.dev0` 属正常，该版本号与书稿算例版本绑定，公开构建以 dev9 区分。

dev9 改善敏感性图长标签和结果表显示，不改变计算结果，CSV、XLSX 保留全精度。已通过自动化和 Windows 云端冻结程序冒烟测试，界面改进尚未在 Windows 真机复测。首轮一台 Windows 10 出现黑窗闪退，原因未定位，后续未复现但未在该机复测。安装包未签名；示例参数不替代现场检测、安全评估或设计审查。不要上传住址、人员信息或未经授权的数据；软件默认无认证，不应暴露公网。

## 准备与启动

1. 在 64 位 Windows 上将压缩包完整解压至用户可写目录，确认 `resivent-desktop.exe`、`使用说明.txt`、`examples/household_example.yaml` 及许可目录存在。
2. 验证 SHA256；若 SmartScreen 提示，先核实来源和摘要，再按说明选择“更多信息 → 仍要运行”。记录操作系统版本、错误信息和是否启动。
3. 双击程序打开桌面窗口；若系统缺少窗口组件会回退本机浏览器。关闭窗口检查进程退出。命令行 `resivent-desktop.exe serve` 默认监听 `127.0.0.1:8765`，终端 Ctrl+C 退出。

## 一户校核示例

1. 在解压目录地址栏输入 `powershell` 并回车，执行：

   ```powershell
   .\resivent-desktop.exe check .\examples\household_example.yaml --out .\results
   .\resivent-desktop.exe sweep .\examples\makeup_sweep.yaml --out .\sweep-results --workers 2
   ```

   检查 `results/result.json`、`results/report.docx` 和扫描结果 XLSX。
2. JSON 中全户设计风量为 **194.0 m³/h**；n₅₀ 为 1.0 / 0.6 时最小机械补风为 **175.6 / 211.7 m³/h**（报告四舍五入到 0.1）。这些仅是示例核对值，15 Pa 为提示阈值而非燃气安全限值。
3. 打开界面的一户校核页，点击“载入随包示例”，依次查看六步并计算；下载 Word 报告时确认扩展名为 `.docx`，JSON 算例数据可再次导入但不是报告。

## 页面检查

- 全户新风：加载默认三居示例、计算，核对设计风量及卧室方法来源；用 JSON 导出后再导入。
- 户内压差：查看厨房负压、补风方案及反算提示；核对示例数据来源。
- 高层竖井：计算并检查楼层曲线；输入错误时应看到可理解的提示。
- 参数扫描：使用小范围因子、观察进度，分别下载并打开 CSV、XLSX、DOCX 结果；不得把组合比例解释为实际建筑群体概率。
- 报告下载：检查报告能打开、中文与单位可读；示例来源须核实。
- 浏览器本地计算：安装包不含运行时，应提示单独准备并提供说明；本机服务模式仍可用。

记录复现步骤、版本和去标识的输入/输出；测试过程中不修改示例源文件，也不要关闭浏览器沙箱或改变系统安全策略。
