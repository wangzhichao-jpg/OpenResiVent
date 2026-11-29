// 仅用于界面展示，不修改计算结果或下载数据。
export function formatResult(value) {
  if (value === null || value === undefined) return '—'
  if (typeof value !== 'number') return String(value)
  if (!Number.isFinite(value)) return '—'
  if (value === 0) return '0'
  const rounded = Number(value.toPrecision(4))
  if (Math.abs(rounded) >= 1e6 || Math.abs(rounded) < 1e-4) {
    return rounded.toExponential(3).replace(/\.?0+e/, 'e').replace('e+', 'e')
  }
  return String(rounded)
}

export function displayName(name, names) {
  return Object.hasOwn(names, name) ? names[name] : name
}

export function sensitivityOption(rows, metricNames, factorNames) {
  return {
    title: { text: '敏感性（主效应极差或标准化秩回归系数）' },
    tooltip: {},
    grid: { left: 12, right: 30, containLabel: true },
    xAxis: { type: 'value' },
    yAxis: {
      type: 'category',
      data: rows.map(x => `${displayName(x.metric, metricNames)} / ${displayName(x.factor, factorNames)}`),
      axisLabel: { interval: 0, width: 180, overflow: 'break' },
    },
    series: [{ type: 'bar', data: rows.map(x => x.value) }],
  }
}
