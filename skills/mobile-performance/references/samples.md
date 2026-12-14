# 性能输入
在本 Skill 目录运行 `python3 scripts/compare.py`，从标准输入传 JSON。以下是合成数据，不能用于真实收益声明。

```json
{
  "metric":"首次可交互","unit":"ms","direction":"lower",
  "before":{"build":"A","samples":[112,100,103],"conditions":{"device":"D","os":"OS1","mode":"release","scenario":"冷启动","data":"50条","network":"离线","warmup":"无","method":"同一追踪标记"}},
  "after":{"build":"B","samples":[93,96,97],"conditions":{"device":"D","os":"OS1","mode":"release","scenario":"冷启动","data":"50条","network":"离线","warmup":"无","method":"同一追踪标记"}}
}
```

每份输入只比较一个非负指标。方向 lower 表示越低越好，higher 表示越高越好。前后条件须完全一致，可补温度和采集窗口字段。绝对差为后减前，改善百分比正数表示中位数改善。P95 用最近秩法；吞吐量等越高越好的指标还要单独检查低尾。脚本不判定显著性，也不验证声明的环境真实性。
