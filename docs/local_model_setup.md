# 无API Key的真实本地模型路径

用户恢复目标后新增的独立路径；以前“必须提供模型端点”的阻塞判断是历史状态。普通兼容API仍可选，本地路径不需要它。当前不是模型微调，也没有商业API调用。

工作区之外的Python3.9环境只读复用原有Torch2.2.0+cu121/NumPy1.26.4，兼容Transformers/tokenizers/safetensors/Accelerate只安装到AI_EDA_Workspace/tools/local_llm_py39。主应用继续使用独立Python3.12，通过JSON行协议与推理子进程通信；退出时关闭该子进程，不启动公网服务。HF_HOME在任务tools目录，离线加载、trust_remote_code=False、只使用校验过的safetensors。

## 已获得的实际证据

- Qwen2.5-1.5B-Instruct，固定revision989aa7980e4cf806f80c7fef2b1adb7bc71aa306，Apache-2.0，3,098,971,928bytes。小文件校验Git blob，权重校验LFS SHA256；官方ModelScope副本哈希相同。模型权重不进项目Git。
- FP16smoke输出512个重复!符号，无工具调用，未放行报告。独立Hello前向探针：151936个logits全NaN；同模型BF16全部有限并生成正常问候。该结论限定本机软件/硬件栈。
- BF16有效协议pilot共三次(v2/v3/v4)，都未完成最终验证/报告。各自真实触发8search+1optimizerfinal=9次SPICE。v3的重复优化企图被预算守卫拒绝。全部raw生成、Token、工具事件和失败状态保留，不计作成功任务。
- 停止对1.5B继续调提示词。公共工具契约现明确副作用、next_action、状态相关的一次完成提醒；RAG模式可显式预取真实上下文，记录为确定性检索而非伪造模型调用。
- 7B模型全部文件已校验。全BF16流式加载仍报CUDA OOM，日志保留；未确认具体host/driver原因。独立target加入bitsandbytes0.45.5，公开镜像轮子匹配官方SHA，NF4原生小矩阵测试通过。
- NF4(doublequant/BF16compute)/SDPA的7Bsmoke已真实通过：加载16.365s，分配6,071,951,360bytes，模型3次响应，历史候选1次新SPICE复验，服务端生成verified_feasible报告。它不是新优化算法收益，历史采集成本仍需计入。
- 保留完整上下文的12000Token上限。生成只读取最后位置logits，7B词表投影限定最后hiddenstate，完整decoder/KV不变。1029Token真实权重探针的BF16lastlogit最大差.03125，argmax与一条贪心生成均相同；不是全输入逐比特等价声明。峰值显存探针下降约869MB；没有从冷/热混合计时宣称速度倍数。

## 本机重放

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
..\tools\python312\python.exe scripts/fetch_local_model.py --model-size 7B
..\tools\python312\python.exe scripts/run_local_agent.py --model-size 7B --output experiments/local_agent_new_smoke --completion-reminders 1 --prefetch-rag
```

依赖target安装参考requirements/local-llm-target-py39.txt；这些是Python3.9/Windows目标轮子，不能直接给主Python3.12导入。完整安装命令与真实错误在EXPERIMENT_LOG。已有实验输出目录拒绝覆盖。

7B兼容smoke与预冻结scripts/evaluate_local_agents.py正式实验均已完成。正式比较四类规格×五个优化器种子×四路径，800max真实调用、3600s墙钟（任务间检查），共享原有v3历史/语料快照，不在试验中修改语料。8次搜索恰为共同Sobol初始化，不把此Agent对照称为BO采集函数性能实验；此前24次预算的数值实验单独保留。

正式评价不得把贪心解码的五个优化器种子称为五次随机LLM采样，也不能用来源文件存在性替代事实引用准确性。规格解析当前仍共享确定性解析器；该配置不能测LLM解析能力。新资源账本独立脚本update_resource_ledger.py，不运行会重写旧交接文档的finalize_docs.py。

来源：[官方1.5B模型](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct)、[官方7B模型](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct)、[官方备用下载说明](https://github.com/QwenLM/Qwen/blob/main/recipes/inference/hf_modelscope/README.md)、[固定Transformers版本Qwen2说明](https://huggingface.co/docs/transformers/v4.44.2/en/model_doc/qwen2)。本地证据在experiments/local_model_setup_v1、local_precision_v1、local_agent_smoke*，失败不删除。

## 最终状态与重放注意

80任务四路径对照、30规格解析和24知识诊断均有真实本地推理证据，结果见agent_report。失败的FP16、三次1.5B协议pilot与7B全BF16 OOM不删除。正式评估后未调参补跑。模型权重仍在任务tools/models，不进Git。

本机已有Torch2.2.0+cu121，可用`--python`替换scripts/run_local_agent.py的解释器路径。独立target需安装requirements/local-llm-target-py39.txt及单独的local-llm-bnb-py39.txt；MCP SDK是另外的Python3.12 target，不可混入主运行路径。新机器需自行准备受支持的CUDA/Torch环境，Windows隔离轮子部署不是通用Linux Docker GPU配方。

正式重放需回到source_git_sha=65a35d9f3eb0cc88bd71025ef45de2af2539e007的语料/历史版本，并使用新输出目录；当前交付文档已更新，不能宣称和原快照相同。语料分块快照及全部输入hash在实验目录。figure脚本只读审计结果，不调用模型或SPICE。新版资源账本update_resource_ledger.py只核算，不重写历史报告。
