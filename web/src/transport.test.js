import { describe, it, expect, vi } from 'vitest'
import { runCalculation, fetchDocx } from './transport'
import { cloneCase, makeupCase } from './cases'

describe('本地和服务计算模式', () => {
  it('报告响应校验内容类型和 ZIP 签名，并显示 API 错误', async () => {
    const type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    const ok=()=>new Response(new Uint8Array([0x50,0x4b,0x03,0x04,0x01]),{status:200,headers:{'content-type':type}})
    expect((await fetchDocx('/report','{}',async()=>ok())).size).toBe(5)
    await expect(fetchDocx('/report','{}',async()=>new Response(JSON.stringify({detail:'输入无效'}),{status:422,headers:{'content-type':'application/json'}}))).rejects.toThrow('HTTP 422）：输入无效')
    await expect(fetchDocx('/report','{}',async()=>new Response('not docx',{status:200,headers:{'content-type':type}}))).rejects.toThrow('不是有效的 DOCX')
    await expect(fetchDocx('/report','{}',async()=>new Response('{}',{status:200,headers:{'content-type':'application/json'}}))).rejects.toThrow('响应类型不正确')
  })
  it('浏览器模式不请求本机服务', async () => {
    const payload=cloneCase('dwelling')
    const local=vi.fn(async data=>({result:data.module}))
    const fetcher=vi.fn(()=>{throw new Error('不应请求')})
    expect(await runCalculation(payload,'browser',{local,fetcher})).toEqual({result:'dwelling_pressure'})
    expect(local).toHaveBeenCalledWith(payload)
    expect(fetcher).not.toHaveBeenCalled()
  })
  it('服务模式发送相同算例且传播错误', async () => {
    const payload=makeupCase(cloneCase('dwelling').input,0.6)
    const fetcher=vi.fn(async()=>({ok:true,json:async()=>({value:2})}))
    expect(await runCalculation(payload,'service',{fetcher})).toEqual({value:2})
    expect(JSON.parse(fetcher.mock.calls[0][1].body)).toEqual(payload)
    expect(payload.module).toBe('makeup_design')
    expect(payload.input.n50_per_h).toBe(0.6)
    await expect(runCalculation(payload,'unknown')).rejects.toThrow('计算模式无效')
  })
})
