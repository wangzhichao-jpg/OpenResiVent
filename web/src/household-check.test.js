import { describe, it, expect } from 'vitest'
import {newHousehold, classifiedHousehold, exportHousehold, importHousehold, loadBundledHousehold, invalidate, setNoise} from './household-check'
import wizard from './HouseholdWizard.vue?raw'
import example from '../../cases/workflows/household_example.yaml?raw'

describe('一户校核算例与状态', () => {
  it('随包示例离线载入，与原 YAML 一致且按钮区分文件用途', () => {
    expect(loadBundledHousehold()).toEqual(importHousehold(example))
    for(const text of ['载入随包示例','下载 Word 报告（.docx）','导出算例数据（JSON，供再次导入，不是报告）','一户校核算例数据.json','下载完整结果数据（JSON，不是报告）','扩展名为 .docx']) expect(wizard).toContain(text)
    expect(wizard).toContain('@click="loadExample"')
  })
  it('导出导入完整复原，包括可选噪声', () => {
    const x=newHousehold(); setNoise(x,true); x.sources['ventrate.area_m2']='用户输入'
    expect(importHousehold(exportHousehold(x))).toEqual(x)
    expect(()=>importHousehold('{}')).toThrow()
  })
  it('支持测试包随附的 YAML 和导出的 JSON，拒绝错误数据', () => {
    const value=importHousehold(example)
    expect(value.ventilation.module).toBe('ventrate')
    expect(value.dwelling.module).toBe('dwelling_pressure')
    expect(importHousehold(exportHousehold(value))).toEqual(value)
    expect(()=>importHousehold('title: [')).toThrow('有效的 JSON 或 YAML')
    expect(()=>importHousehold('title: bad')).toThrow('格式无效')
  })
  it('按输入与示例逐项标识来源', () => {
    const x=newHousehold();x.ventilation.input.bedrooms[0].area_m2=20
    const y=classifiedHousehold(x)
    expect(y.sources['ventrate.bedrooms[1].area_m2']).toBe('用户输入')
    expect(y.sources['ventrate.area_m2']).toContain('假设')
  })
  it('修改上游标记下游失效', () => {
    expect(invalidate([true,true,true,true,true,true],2)).toEqual([true,true,false,false,false,false])
  })
})
