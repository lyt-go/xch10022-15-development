<template>
  <section class="page phasing-page">
    <header class="page-head">
      <div>
        <h2>陶器分期复核</h2>
        <p class="page-desc">
          组合陶片批量分期入口：保留陶片本体、组合证据与逐项签收结果。同一陶片只保留一条当前分期，
          重送沿用原凭据不重签；入库只认已核定分期与组合成员，待清洗件给出补证项而不临时入库。
        </p>
      </div>
    </header>

    <p v-if="message" class="error-text" role="status">{{ message }}</p>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">陶片总数</span>
        <strong class="stat-value">{{ sherds.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">待清洗</span>
        <strong class="stat-value">{{ sherds.filter((s) => s['清洗状态'] !== '已清洗').length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已签收分期</span>
        <strong class="stat-value">{{ sherds.filter((s) => s['当前分期']).length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已入库</span>
        <strong class="stat-value">{{ sherds.filter((s) => s.status === '已入库').length }}</strong>
      </article>
    </div>

    <h3 class="section-title">① 陶片本体与当前分期凭据</h3>
    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th>陶片编号</th><th>部位/器型</th><th>清洗状态</th><th>证据独立性</th>
          <th>当前分期</th><th>分期凭据</th><th>状态</th><th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="sherd in sherds" :key="sherd.id" :data-status="String(sherd.status)">
          <td>{{ sherd['陶片编号'] }}</td>
          <td>{{ sherd['部位'] }} / {{ sherd['器型类型'] }}</td>
          <td>
            <span :class="{ 'tag-warn': sherd['清洗状态'] !== '已清洗' }">{{ sherd['清洗状态'] }}</span>
          </td>
          <td>{{ sherd['证据独立性'] }}</td>
          <td>{{ sherd['当前分期'] || '—' }}</td>
          <td>{{ credentialNo(sherd) || '—' }}</td>
          <td>{{ sherd.status }}</td>
          <td class="row-actions">
            <button
              v-if="sherd['清洗状态'] !== '已清洗'"
              class="link" type="button"
              :data-testid="`clean-${sherd.id}`"
              @click="cleanSherd(Number(sherd.id))"
            >清洗登记</button>
            <button class="link" type="button" :data-testid="`warehouse-sherd-${sherd.id}`" @click="warehouseSherd(Number(sherd.id))">
              单件入库
            </button>
          </td>
        </tr>
      </tbody>
    </table></div>

    <h3 class="section-title">② 组合证据与成员核定</h3>
    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th>组合编号</th><th>组合名称</th><th>成员陶片</th><th>组合依据</th>
          <th>核定状态</th><th>核定人</th><th>当前分期</th><th>状态</th><th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="asm in assemblages" :key="asm.id" :data-status="String(asm.status)">
          <td>{{ asm['组合编号'] }}</td>
          <td>{{ asm['组合名称'] }}</td>
          <td>{{ joinList(asm['成员陶片']) }}</td>
          <td>{{ asm['组合依据'] }}</td>
          <td>
            <span :class="{ 'tag-warn': asm['核定状态'] !== '已核定' }">{{ asm['核定状态'] }}</span>
          </td>
          <td>{{ asm['核定人'] || '—' }}</td>
          <td>{{ asm['当前分期'] || '—' }}</td>
          <td>{{ asm.status }}</td>
          <td class="row-actions">
            <button
              v-if="asm['核定状态'] !== '已核定'"
              class="link" type="button"
              :data-testid="`confirm-asm-${asm.id}`"
              @click="confirmAssemblage(Number(asm.id))"
            >成员核定</button>
            <button class="link" type="button" :data-testid="`warehouse-asm-${asm.id}`" @click="warehouseAssemblage(Number(asm.id))">
              组合入库
            </button>
          </td>
        </tr>
      </tbody>
    </table></div>

    <h3 class="section-title">③ 新增分期申请（逐项签收）</h3>
    <form class="apply-form" @submit.prevent="submitApply">
      <label class="create-field">
        <span>鉴定人</span>
        <input v-model="appraiser" data-testid="appraiser" placeholder="如：鉴定人甲" required />
      </label>
      <table class="data-table">
        <thead>
          <tr><th>选</th><th>陶片编号</th><th>清洗状态</th><th>当前分期</th><th>申请分期</th><th>依据</th></tr>
        </thead>
        <tbody>
          <tr v-for="sherd in sherds" :key="sherd.id">
            <td><input v-model="selected" type="checkbox" :value="sherd['陶片编号']" /></td>
            <td>{{ sherd['陶片编号'] }}</td>
            <td>{{ sherd['清洗状态'] }}</td>
            <td>{{ sherd['当前分期'] || '—' }}</td>
            <td>
              <input v-model="periods[String(sherd['陶片编号'])]" :data-testid="`period-${sherd['陶片编号']}`" placeholder="申请分期" />
            </td>
            <td>
              <input v-model="reasons[String(sherd['陶片编号'])]" placeholder="分期依据" />
            </td>
          </tr>
        </tbody>
      </table>
      <label class="create-field">
        <span>申请说明</span>
        <input v-model="note" data-testid="apply-note" placeholder="可选" />
      </label>
      <div class="page-actions">
        <button class="btn primary" data-testid="submit-apply" type="submit" :disabled="submitting">
          {{ submitting ? '提交中…' : '提交分期申请' }}
        </button>
      </div>
    </form>

    <div v-if="lastBatch" class="result-panel" data-testid="last-batch">
      <h4>最近批次 {{ lastBatch['批次编号'] }}：{{ lastBatch['批次状态'] }}（{{ lastBatch['签收统计'] }}）</h4>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr><th>陶片</th><th>签收状态</th><th>凭据/补证/阻断</th></tr>
        </thead>
        <tbody>
          <tr v-for="r in lastBatch['签收结果']" :key="r['陶片编号']" :data-sign="r['签收状态']">
            <td>{{ r['陶片编号'] }}</td>
            <td>
              <span :class="signClass(r['签收状态'])">{{ r['签收状态'] }}</span>
              <em v-if="r['是否沿用']" class="reuse-hint">（沿用原凭据，未重签）</em>
            </td>
            <td>{{ r['凭据编号'] || r['补证项'] || r['阻断原因'] }}</td>
          </tr>
        </tbody>
      </table></div>
    </div>

    <h3 class="section-title">④ 分期申请批次历史</h3>
    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr><th>批次编号</th><th>鉴定人</th><th>申请陶片</th><th>批次状态</th><th>签收统计</th><th>提交时间</th></tr>
      </thead>
      <tbody>
        <tr v-for="batch in batches" :key="batch.id" :data-status="String(batch.status)">
          <td>{{ batch['批次编号'] }}</td>
          <td>{{ batch['鉴定人'] }}</td>
          <td>{{ joinList(batch['申请陶片']) }}</td>
          <td>{{ batch['批次状态'] }}</td>
          <td>{{ batch['签收统计'] }}</td>
          <td>{{ batch['提交时间'] }}</td>
        </tr>
        <tr v-if="!batches.length">
          <td colspan="6" class="empty-state">暂无分期申请，可在上方勾选陶片提交</td>
        </tr>
      </tbody>
    </table></div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import {
  applyPhasing,
  listEntries,
  phasingAction,
} from '@/api/backend-service'
import type { ActionResult, EntryRow } from '@/data/types'

type SignRow = {
  陶片编号: string
  签收状态: string
  凭据编号?: string
  补证项?: string
  阻断原因?: string
  是否沿用?: boolean
  [field: string]: string | boolean | undefined
}

type BatchRow = EntryRow & {
  批次编号: string
  批次状态: string
  签收统计: string
  申请陶片: string[]
  签收结果: SignRow[]
  提交时间: string
}

const sherds = ref<EntryRow[]>([])
const assemblages = ref<EntryRow[]>([])
const batches = ref<BatchRow[]>([])
const appraiser = ref('')
const note = ref('')
const selected = ref<string[]>([])
const periods = reactive<Record<string, string>>({})
const reasons = reactive<Record<string, string>>({})
const message = ref('')
const submitting = ref(false)
const lastBatch = ref<BatchRow | null>(null)
let requestSeq = 0

function credentialNo(sherd: EntryRow): string {
  const cred = sherd['当前分期凭据']
  return cred && typeof cred === 'object' ? String((cred as Record<string, unknown>)['凭据编号'] ?? '') : ''
}

function joinList(value: string | number | boolean | unknown): string {
  return Array.isArray(value) ? value.map((item) => String(item)).join('、') : String(value ?? '')
}

function signClass(status: string): string {
  if (status === '已签收') return 'tag-ok'
  if (status === '冲突阻断') return 'tag-danger'
  return 'tag-warn'
}

function notify(result: ActionResult) {
  message.value = result.message
}

async function reload() {
  const seq = ++requestSeq
  const [sherdPage, asmPage, batchPage] = await Promise.all([
    listEntries('ceramic_sherd'),
    listEntries('ceramic_assemblage'),
    listEntries('phasing_application'),
  ])
  if (seq !== requestSeq) return
  sherds.value = sherdPage.items
  assemblages.value = asmPage.items
  batches.value = batchPage.items as BatchRow[]
}

async function submitApply() {
  message.value = ''
  if (!selected.value.length) {
    message.value = '请至少勾选一片陶片'
    return
  }
  submitting.value = true
  try {
    const result = await applyPhasing(
      appraiser.value.trim(),
      selected.value.map((code) => ({
        陶片编号: code,
        申请分期: periods[code] ?? '',
        依据: reasons[code] ?? '',
      })),
      note.value,
    )
    notify(result)
    if (result.ok && result.entry) lastBatch.value = result.entry as BatchRow
    await reload()
  } catch (error) {
    message.value = error instanceof Error ? error.message : '分期申请提交失败'
  } finally {
    submitting.value = false
  }
}

async function cleanSherd(id: number) {
  const result = await phasingAction(`sherds/${id}/clean`)
  notify(result)
  await reload()
}

async function confirmAssemblage(id: number) {
  const result = await phasingAction(`assemblages/${id}/confirm`, { 核定人: '组合核定人' })
  notify(result)
  await reload()
}

async function warehouseSherd(id: number) {
  const result = await phasingAction(`sherds/${id}/warehouse`)
  notify(result)
  await reload()
}

async function warehouseAssemblage(id: number) {
  const result = await phasingAction(`assemblages/${id}/warehouse`)
  notify(result)
  await reload()
}

onMounted(reload)
</script>
