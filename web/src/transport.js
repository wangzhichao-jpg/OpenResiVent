import { localCalculate } from './local-compute'

// 浏览器无法确认用户是否保存文件；此处只验证服务端响应。
export async function fetchDocx(url, payload, request=fetch) {
  const response=await request(url,{method:'POST',headers:{'Content-Type':'application/json'},body:payload})
  if (!response.ok) {
    let detail=''
    try { const value=await response.json(); detail=typeof value.detail==='string' ? value.detail : JSON.stringify(value.detail || value.errors || '') } catch { /* 非 JSON 错误响应 */ }
    throw new Error(`报告生成失败（HTTP ${response.status}）${detail ? '：'+detail : ''}`)
  }
  const type=response.headers.get('content-type') || ''
  if (!type.toLowerCase().includes('application/vnd.openxmlformats-officedocument.wordprocessingml.document')) throw new Error('报告响应类型不正确，未启动下载')
  const blob=await response.blob()
  const bytes=new Uint8Array(await blob.slice(0,4).arrayBuffer())
  if (bytes.length<4 || bytes[0]!==0x50 || bytes[1]!==0x4b || bytes[2]!==0x03 || bytes[3]!==0x04) throw new Error('报告内容不是有效的 DOCX 容器，未启动下载')
  return blob
}

// 浏览器模式绝不调用服务端；依赖注入供无浏览器自动测试。
export async function runCalculation(payload, mode, options={}) {
  if (mode === 'browser') return (options.local || localCalculate)(payload)
  if (mode !== 'service') throw new Error('计算模式无效')
  const request = options.fetcher || fetch
  const response = await request('/run', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)})
  const result = await response.json()
  if (!response.ok) throw new Error(JSON.stringify(result.detail || result.errors || result))
  return result
}
