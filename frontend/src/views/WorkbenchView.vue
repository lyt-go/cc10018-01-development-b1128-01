<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="evidencePanel" class="evidence-panel" data-testid="workbench-evidence">
      <h3>采样证据受理</h3>
      <p v-if="evidencePanel.pending_site_codes.length" class="error-text" data-testid="workbench-pending-codes">
        有样本未确认，报告保留为草稿；待补齐站号：{{ evidencePanel.pending_site_codes.join('、') }}
      </p>
      <p v-else-if="evidencePanel.accepted_site_codes.length" data-testid="workbench-accepted-codes">
        本次受理计入站号：{{ evidencePanel.accepted_site_codes.join('、') }}
      </p>
      <p v-if="evidencePanel.submission" data-testid="workbench-first-submission">
        第一次提交：{{ evidencePanel.submission.accepted ? '已受理' : '未受理' }}，
        站号：{{ evidencePanel.submission.site_codes.join('、') || '—' }}，
        样本：{{ evidencePanel.submission.sample_ids.join('、') || '—' }}
      </p>
      <button class="btn" type="button" data-testid="workbench-query-submission" @click="queryReportSubmission">
        回查第一次提交是否受理
      </button>
    </div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  downloadEntries,
  listEntries,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import {
  getSubmissionStatus,
  listVerificationSheets,
  type SubmissionReceipt,
} from '@/api/evidence-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const isReportModule = meta.key === 'assessment_report'
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const evidencePanel = ref<{
  pending_site_codes: string[]
  accepted_site_codes: string[]
  submission: SubmissionReceipt | null
} | null>(null)
const activeReportId = ref<number | null>(null)
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === meta.statuses[meta.statuses.length - 1]).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const params: Record<string, unknown> = {}
    if (isReportModule && action === '提交报告') {
      // 提交报告前先凭监测周期找到站点核对单，并把勾选的样本一起送审。
      const reportPeriod = String(row['监测周期'] ?? '')
      const sheets = await listVerificationSheets(reportPeriod)
      const sheet = sheets[sheets.length - 1]
      if (!sheet) {
        throw new Error('该报告监测周期还没有站点核对单，请先在取证工作台建立核对单')
      }
      params.sheet_id = sheet.id
      params.operator = '报告员'
    }
    const result = await applyAction(meta.key, Number(row.id), action, params)
    if (isReportModule && action === '提交报告') {
      // 先刷新列表，再写受理提示，避免刷新时把错误提示清掉。
      await reload()
      await handleEvidenceOutcome(Number(row.id), result)
      return
    }
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function handleEvidenceOutcome(rowId: number, result: { ok: boolean; message: string; context?: unknown }) {
  const context = (result.context ?? {}) as {
    first?: SubmissionReceipt | null
    accepted?: SubmissionReceipt | null
    latest?: SubmissionReceipt | null
    draft?: { selected_samples?: number[] } | null
    sheet_id?: number
  }
  const latest = context.latest ?? null
  evidencePanel.value = {
    pending_site_codes: latest?.pending_site_codes ?? [],
    accepted_site_codes: latest?.site_codes ?? [],
    submission: context.first ?? null,
  }
  activeReportId.value = rowId
  if (!result.ok) {
    errorMessage.value = result.message
  }
}

async function queryReportSubmission() {
  if (!activeReportId.value) {
    errorMessage.value = '请先对一份报告执行提交报告，再回查受理记录'
    return
  }
  try {
    const report = rows.value.find((row) => Number(row.id) === Number(activeReportId.value))
    const period = String(report?.['监测周期'] ?? '')
    const sheets = await listVerificationSheets(period)
    const sheet = sheets[sheets.length - 1]
    if (!sheet) throw new Error('找不到该报告对应的站点核对单')
    const overview = await getSubmissionStatus(Number(activeReportId.value), sheet.id)
    const latest = overview.latest
    evidencePanel.value = {
      pending_site_codes: latest?.pending_site_codes ?? [],
      accepted_site_codes: latest?.site_codes ?? [],
      submission: overview.first,
    }
    if (!overview.first) errorMessage.value = '还没有查到提交记录'
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '受理记录回查失败'
  }
}

async function reload() {
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>

<style scoped>
.evidence-panel {
  margin-top: 14px;
  padding: 12px 14px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
}
.evidence-panel h3 { margin: 0 0 8px; font-size: 14px; }
.evidence-panel p { margin: 4px 0; font-size: 13px; }
</style>
