import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createRenderer, h, nextTick, ssrContextKey } from 'vue'
import Sweep from './Sweep.vue'
import { encodeDefinition, exampleDefinition } from './sweep'

vi.mock('echarts',()=>({init:()=>({setOption:vi.fn(),dispose:vi.fn()})}))

function renderer() {
  const node=(type,text='')=>({type,text,children:[],parent:null,props:{}})
  const render=createRenderer({
    createElement:type=>node(type),createText:text=>node('text',text),createComment:text=>node('comment',text),
    setText:(n,text)=>{n.text=text},setElementText:(n,text)=>{n.text=text;n.children=[]},
    patchProp:(n,key,old,value)=>{n.props[key]=value},
    insert:(n,parent,anchor)=>{if(n.parent){const i=n.parent.children.indexOf(n);if(i>=0)n.parent.children.splice(i,1)};n.parent=parent;const i=anchor?parent.children.indexOf(anchor):-1;if(i<0)parent.children.push(n);else parent.children.splice(i,0,n)},
    remove:n=>{if(n.parent){const i=n.parent.children.indexOf(n);if(i>=0)n.parent.children.splice(i,1);n.parent=null}},
    parentNode:n=>n.parent,nextSibling:n=>{const p=n.parent;if(!p)return null;return p.children[p.children.indexOf(n)+1] || null},
  })
  // Vitest 的 Node 模式编译为 SSR；只挂载真实 setup，界面渲染另由构建和浏览器验收。
  const app=render.createApp({...Sweep,render:()=>null})
  app.provide(ssrContextKey,{modules:new Set()})
  for(const name of ['el-card','el-alert','el-select','el-option','el-checkbox','el-input','el-input-number','el-checkbox-group','el-button','el-table','el-table-column']) {
    app.component(name,{setup(props,{slots}){return ()=>h('div',slots.default?.())}})
  }
  const vm=app.mount(node('root'))
  return {app,view:vm.$.setupState}
}
const reply=(body,status=200)=>({ok:status>=200&&status<300,status,json:async()=>body,blob:async()=>new Blob(['data'])})
const settle=async()=>{for(let i=0;i<8;i++){await Promise.resolve();await nextTick()}}
let store
beforeEach(()=>{
  vi.useFakeTimers()
  store=new Map()
  vi.stubGlobal('sessionStorage',{getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)})
  vi.stubGlobal('document',{createElement:()=>({click:vi.fn()})})
  vi.stubGlobal('URL',{createObjectURL:()=> 'blob:test',revokeObjectURL:vi.fn()})
})
afterEach(()=>{vi.useRealTimers();vi.unstubAllGlobals()})

describe('扫描组件任务状态',()=>{
  it('提交、无编号的进度响应、三种下载，以及切换与导入清除任务',async()=>{
    const fetch=vi.fn(async(url,options)=>{
      if(url==='/sweep' && options?.method==='POST')return reply({job_id:'job-123',status:'running',completed:0,total:2})
      if(url==='/sweep/job-123')return reply({status:'completed',completed:2,total:2})
      if(url==='/sweep/job-123/results')return reply({metrics:{},groups:[],sensitivity:[]})
      if(url.startsWith('/sweep/job-123/files/'))return reply({})
      throw new Error(`意外请求 ${url}`)
    })
    vi.stubGlobal('fetch',fetch)
    const {app,view}=renderer()
    await view.run()
    expect(view.jobId).toBe('job-123')
    expect(view.state.job_id).toBeUndefined()
    for(const name of ['samples.csv','results.xlsx','summary.docx']) {
      await view.download(name)
      expect(fetch).toHaveBeenCalledWith(`/sweep/job-123/files/${name}`)
      expect(view.downloadStatus).toContain(`已保存 ${name}`)
    }
    expect(JSON.parse(store.get('orv-sweep-job')).id).toBe('job-123')
    view.selectKind('makeup')
    expect(view.jobId).toBeNull();expect(store.has('orv-sweep-job')).toBe(false)
    await view.run()
    await view.importDefinition({target:{files:[{text:async()=>encodeDefinition(exampleDefinition('shaft'))}]}})
    expect(view.jobId).toBeNull();expect(store.has('orv-sweep-job')).toBe(false)
    app.unmount()
  })
  it.each([[404,'扫描任务不存在（程序可能已重启），请重新扫描'],[409,'扫描尚未完成'],[503,'下载失败（HTTP 503）']])('下载 HTTP %s 时显示原因',async(status,message)=>{
    vi.stubGlobal('fetch',vi.fn(async(url,options)=>{
      if(url==='/sweep' && options?.method==='POST')return reply({job_id:'job-123',status:'running'})
      if(url==='/sweep/job-123')return reply({status:'completed',completed:2,total:2})
      if(url==='/sweep/job-123/results')return reply({metrics:{},groups:[],sensitivity:[]})
      if(url.endsWith('/files/results.xlsx'))return reply({},status)
      throw new Error('意外请求')
    }))
    const {app,view}=renderer()
    await view.run();await view.download('results.xlsx')
    expect(view.error).toBe(message);expect(view.downloadStatus).toBe('')
    app.unmount()
  })
  it('恢复已保存编号并在轮询 404 时清除和提示',async()=>{
    store.set('orv-sweep-job',JSON.stringify({id:'saved-123',kind:'makeup'}))
    const fetch=vi.fn(async()=>reply({},404));vi.stubGlobal('fetch',fetch)
    const {app,view}=renderer()
    await settle()
    expect(fetch).toHaveBeenCalledWith('/sweep/saved-123')
    expect(view.jobId).toBeNull();expect(view.state).toBeNull();expect(store.has('orv-sweep-job')).toBe(false)
    expect(view.error).toBe('扫描任务不存在（程序可能已重启），请重新扫描')
    app.unmount()
  })
})
