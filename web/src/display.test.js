import { describe, expect, it } from 'vitest'
import { displayName, formatResult, sensitivityOption } from './display'

describe('结果仅展示格式', () => {
  it.each([
    [12.345678901234, '12.35'], [-0.12345678, '-0.1235'],
    [0, '0'], [-0, '0'], [1234.56, '1235'],
    [0.000012346, '1.235e-5'], [12345678, '1.235e7'],
    [1e-12, '1e-12'], [null, '—'], [undefined, '—'],
    [NaN, '—'], [Infinity, '—'], ['good', 'good'], [false, 'false'],
  ])('将 %s 显示为 %s', (input, expected) => {
    expect(formatResult(input)).toBe(expected)
  })
  it('指标和因子使用中文映射，未知名称原样保留', () => {
    const metrics = { mechanical_m3_s: '最小机械补风（m³/s）' }
    const factors = { n50_per_h: '气密性（次/h）', hood_m3_h: '油烟机风量（m³/h）', bedrooms: '卧室数' }
    expect(displayName('mechanical_m3_s', metrics)).toBe('最小机械补风（m³/s）')
    expect(displayName('n50_per_h', factors)).toBe('气密性（次/h）')
    expect(displayName('hood_m3_h', factors)).toBe('油烟机风量（m³/h）')
    expect(displayName('bedrooms', factors)).toBe('卧室数')
    expect(displayName('unknown', factors)).toBe('unknown')
    expect(displayName('toString', factors)).toBe('toString')
  })
  it('敏感性图包含全部标签、自动留边并保持原始数值', () => {
    const rows = [{ metric: 'm', factor: 'f', value: 0.123456789012345 }]
    const original = structuredClone(rows)
    const option = sensitivityOption(rows, { m: '很长的敏感性指标标签' }, { f: '非常长的参数名称' })
    expect(option.grid.containLabel).toBe(true)
    expect(option.yAxis.axisLabel).toMatchObject({ interval: 0, width: 180, overflow: 'break' })
    expect(option.yAxis.data[0]).toBe('很长的敏感性指标标签 / 非常长的参数名称')
    expect(option.series[0].data[0]).toBe(original[0].value)
    expect(rows).toEqual(original)
  })
})
