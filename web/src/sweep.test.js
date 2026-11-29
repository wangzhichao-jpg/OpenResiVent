import { describe, it, expect, vi } from 'vitest'
import YAML from 'yaml'
import { reactive } from 'vue'
import shaft from '../../cases/studies/shaft_sweep.yaml?raw'
import makeup from '../../cases/studies/makeup_sweep.yaml?raw'
import { exampleDefinition, baseCase, makeDraft, buildDefinition, encodeDefinition, parseDefinition, restoreSweepJob, clearSweepSession, mergeSweepProgress, sweepDownloadUrl, sweepHttpError } from './sweep'

describe('扫描界面定义映射',()=>{
  it.each([['shaft',shaft],['makeup',makeup]])('%s 与研究定义一致',(kind,text)=>{
    const original=YAML.parse(text)
    const result=buildDefinition(exampleDefinition(kind),makeDraft(original),Object.keys(original.metrics),'factorial',42,20)
    expect(result).toEqual(original)
    expect(parseDefinition(encodeDefinition(result))).toEqual({kind,spec:original})
    expect(baseCase(kind).module).toBe(kind==='shaft'?'shaft':'makeup_design')
  })
  it('可处理界面 ref 中的响应式定义，不改变原定义',()=>{
    const spec=reactive(exampleDefinition('makeup'))
    const before=JSON.stringify(spec)
    expect(buildDefinition(spec,makeDraft(spec),Object.keys(spec.metrics),'factorial',42,20)).toEqual(exampleDefinition('makeup'))
    expect(JSON.stringify(spec)).toBe(before)
  })
  it('支持水平选择、连续范围及确定性种子',()=>{
    const spec=exampleDefinition('makeup');const draft=makeDraft(spec)
    draft[0].kind='range';draft[0].text='[0.6, 3]';draft[1].enabled=false
    const result=buildDefinition(spec,draft,['opening_m2'],'lhs',2026,20)
    expect(result.factors.n50_per_h.range).toEqual([0.6,3]);expect(result.factors.hood_m3_h).toBeUndefined()
    expect(result.seed).toBe(2026);expect(result.count).toBe(20)
    expect(()=>buildDefinition(spec,draft,['opening_m2'],'factorial',1,20)).toThrow()
    expect(()=>parseDefinition('method: other')).toThrow()
  })
})

describe('扫描任务和下载',()=>{
  it('POST 后轮询不含编号，完成后仍使用原任务号下载三种文件',async()=>{
    const request=vi.fn()
      .mockResolvedValueOnce({job_id:'real-job-123',status:'running',completed:0,total:2})
      .mockResolvedValueOnce({status:'running',completed:1,total:2})
      .mockResolvedValueOnce({status:'completed',completed:2,total:2})
    const post=await request('/sweep')
    const saved=restoreSweepJob({id:post.job_id,kind:'makeup'})
    let state=mergeSweepProgress(null,post)
    state=mergeSweepProgress(state,await request(`/sweep/${saved.id}`))
    expect(sweepDownloadUrl(saved.id,state,'results.xlsx')).toBeNull()
    state=mergeSweepProgress(state,await request(`/sweep/${saved.id}`))
    expect(state.job_id).toBeUndefined()
    expect(['samples.csv','results.xlsx','summary.docx'].map(name=>sweepDownloadUrl(saved.id,state,name))).toEqual([
      '/sweep/real-job-123/files/samples.csv','/sweep/real-job-123/files/results.xlsx','/sweep/real-job-123/files/summary.docx'])
    expect(sweepDownloadUrl(null,state,'results.xlsx')).toBeNull()
    expect(sweepDownloadUrl(saved.id,state,'other')).toBeNull()
    expect(mergeSweepProgress(state,{status:'completed',job_id:'wrong'}).job_id).toBeUndefined()
  })
  it('恢复有效任务；切换模型、导入定义或新扫描时清除旧任务',()=>{
    expect(restoreSweepJob({id:'saved-1',kind:'shaft'})).toEqual({id:'saved-1',kind:'shaft'})
    expect(restoreSweepJob({id:'',kind:'shaft'})).toBeNull()
    expect(restoreSweepJob({id:'saved-1',kind:'unknown'})).toBeNull()
    expect(restoreSweepJob({id:'../unsafe',kind:'makeup'})).toBeNull()
    for(const action of ['切换模型','导入定义','新扫描']) {
      const cleared=clearSweepSession()
      expect(cleared,action).toEqual({id:null,state:null,result:null})
      expect(sweepDownloadUrl(cleared.id,cleared.state,'results.xlsx')).toBeNull()
    }
  })
  it('任务失效和下载错误显示中文原因',()=>{
    const cleared=clearSweepSession()
    expect(cleared.id).toBeNull()
    expect(sweepHttpError(404)).toBe('扫描任务不存在（程序可能已重启），请重新扫描')
    expect(sweepHttpError(409)).toBe('扫描尚未完成')
    expect(sweepHttpError(500)).toBe('下载失败（HTTP 500）')
  })
})
