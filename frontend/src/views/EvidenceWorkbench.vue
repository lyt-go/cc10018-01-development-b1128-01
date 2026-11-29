<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>取证工作台</h2>
        <p class="page-desc">
          按监测周期核对监测站点，归并旧站名与站号，凭站点核对单把有归属的采样证据交给评价报告。
        </p>
      </div>
      <div class="page-actions">
        <label class="inline-field">
          <span>监测周期</span>
          <input v-model="period" data-testid="evidence-period" placeholder="如：2026-06~2026-08" />
        </label>
        <button class="btn" data-testid="evidence-reload" type="button" @click="reloadAll">刷新</button>
      </div>
    </header>

    <p v-if="message" class="notice" data-testid="evidence-message">{{ message }}</p>
    <p v-if="errorMessage" class="error-text" data-testid="evidence-error">{{ errorMessage }}</p>

    <!-- 站点目录：旧站名与站号归并 -->
    <section class="panel" data-testid="station-directory">
      <header class="panel-head">
        <h3>站点目录与旧站名归并</h3>
        <span class="panel-desc">曾用简称写在站号上，只凭共用简称的样本不会被自动归属。</span>
      </header>

      <form class="filter-bar" @submit.prevent="submitStation">
        <label class="filter-item"><span>站点编号</span><input v-model="newStation.code" data-testid="station-create-code" placeholder="如 BW-03" /></label>
        <label class="filter-item"><span>站点名称</span><input v-model="newStation.name" data-testid="station-create-name" placeholder="如 北湾三号站" /></label>
        <label class="filter-item"><span>所属海域</span><input v-model="newStation.area" data-testid="station-create-area" placeholder="如 渤海" /></label>
        <label class="filter-item"><span>曾用简称（顿号分隔）</span><input v-model="newStation.aliases" data-testid="station-create-aliases" placeholder="如 北湾" /></label>
        <button class="btn primary" type="submit" data-testid="station-create-submit">登记监测站点</button>
      </form>

      <table class="data-table">
        <thead>
          <tr>
            <th>站号</th><th>当前站名</th><th>曾用简称</th><th>所属海域</th><th>启用/停用</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="station in stations" :key="station.id" :data-testid="`station-${station.site_code}`">
            <td>{{ station.site_code }}</td>
            <td>{{ station.site_name }}</td>
            <td>
              <span v-if="station.aliases.length" data-testid="station-aliases">{{ station.aliases.join('、') }}</span>
              <span v-else class="muted">—</span>
            </td>
            <td>{{ station.area }}</td>
            <td>{{ station.enabled_at || '—' }} / {{ station.disabled_at || '—' }}</td>
            <td class="row-actions">
              <button class="link" type="button" :data-testid="`rename-${station.site_code}`" @click="openRename(station)">
                更名
              </button>
              <button class="link" type="button" :data-testid="`alias-${station.site_code}`" @click="openAlias(station)">
                归并旧站名
              </button>
            </td>
          </tr>
        </tbody>
      </table>

      <div v-if="renameTarget" class="inline-form" data-testid="rename-form">
        <strong>站点更名：{{ renameTarget.site_code }}</strong>
        <label class="inline-field"><span>新站名</span><input v-model="renameValue" data-testid="rename-value" /></label>
        <label class="inline-field"><span>原因</span><input v-model="renameReason" data-testid="rename-reason" /></label>
        <button class="btn primary" type="button" data-testid="rename-submit" @click="submitRename">确认更名</button>
        <button class="btn ghost" type="button" @click="renameTarget = null">取消</button>
      </div>

      <div v-if="aliasTarget" class="inline-form" data-testid="alias-form">
        <strong>归并旧站名：{{ aliasTarget.site_code }}</strong>
        <label class="inline-field"><span>旧简称</span><input v-model="aliasValue" data-testid="alias-value" /></label>
        <label class="inline-field"><span>说明</span><input v-model="aliasNote" data-testid="alias-note" /></label>
        <button class="btn primary" type="button" data-testid="alias-submit" @click="submitAlias">归并</button>
        <button class="btn ghost" type="button" @click="aliasTarget = null">取消</button>
      </div>
    </section>

    <!-- 水样目录：核对前先看清填报站点与原站号 -->
    <section class="panel" data-testid="sample-catalog">
      <header class="panel-head">
        <h3>本监测期水样目录</h3>
        <span class="panel-desc">原站号为空、只写旧简称的样本必须人工核对，不会被自动归属。</span>
      </header>
      <table class="data-table">
        <thead><tr><th>样本编号</th><th>样本</th><th>填报站点</th><th>原站号</th><th>状态</th></tr></thead>
        <tbody>
          <tr v-for="sample in samples" :key="sample.sample_id" :data-testid="`catalog-sample-${sample.sample_id}`">
            <td>{{ sample.sample_code }}</td>
            <td>{{ sample.sample_title }}</td>
            <td>{{ sample.site_label }}</td>
            <td>{{ sample.original_code || '—' }}</td>
            <td>{{ sample.status }}</td>
          </tr>
          <tr v-if="!samples.length">
            <td colspan="5" class="empty-state">本监测期没有水样</td>
          </tr>
        </tbody>
      </table>
    </section>

    <!-- 站点核对单 -->
    <section class="panel" data-testid="verification-sheets">
      <header class="panel-head">
        <h3>站点核对单</h3>
        <span class="panel-desc">圈定同一监测期的站点与样本；样本按原站号核对，未确认的停在待核对。</span>
      </header>

      <form class="filter-bar" @submit.prevent="submitSheet">
        <label class="filter-item">
          <span>核对单名称</span>
          <input v-model="sheetTitle" data-testid="sheet-title" placeholder="如：2026夏季站点核对单" />
        </label>
        <button class="btn primary" data-testid="sheet-create" type="submit" :disabled="sheetCreating">
          {{ sheetCreating ? '提交中…' : '建立本监测期核对单' }}
        </button>
      </form>

      <div class="checkbox-grid" data-testid="sheet-station-picker">
        <span class="picker-label">纳入核对的站点（{{ period }}）</span>
        <label v-for="station in periodStations" :key="station.id" class="checkbox-item">
          <input v-model="sheetStationCodes" type="checkbox" :value="station.site_code"
                 :data-testid="`sheet-station-${station.site_code}`" />
          {{ station.site_code }} {{ station.site_name }}
        </label>
      </div>

      <table class="data-table">
        <thead>
          <tr><th>编号</th><th>监测周期</th><th>名称</th><th>站点</th><th>样本</th><th>版本</th><th>状态</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="sheet in sheets" :key="sheet.id" :data-testid="`sheet-row-${sheet.id}`">
            <td>{{ sheet.id }}</td>
            <td>{{ sheet.period }}</td>
            <td>{{ sheet.title }}</td>
            <td>{{ sheet.station_codes.join('、') }}</td>
            <td>{{ sheet.sample_ids.length }} 份 / 待核对 {{ sheet.pending_count ?? 0 }}</td>
            <td>第 {{ sheet.revision }} 版</td>
            <td>{{ sheet.status }}</td>
            <td class="row-actions">
              <button class="link" type="button" :data-testid="`sheet-open-${sheet.id}`" @click="selectSheet(sheet.id)">
                打开
              </button>
            </td>
          </tr>
          <tr v-if="!sheets.length">
            <td colspan="8" class="empty-state">本监测期还没有核对单，先勾选站点建立一张</td>
          </tr>
        </tbody>
      </table>

      <div v-if="activeSheet" class="sheet-detail" data-testid="sheet-detail">
        <header class="panel-head">
          <h3>核对单 #{{ activeSheet.id }} · {{ activeSheet.title }}</h3>
          <span class="panel-desc">
            已确认 {{ activeSheet.confirmed_count }} 份，待核对 {{ activeSheet.pending_count }} 份
            <template v-if="activeSheet.pending_site_codes?.length">
              ；待补齐站号：{{ activeSheet.pending_site_codes.join('、') }}
            </template>
          </span>
        </header>

        <table class="data-table">
          <thead>
            <tr><th>样本</th><th>填报站点</th><th>原站号</th><th>核对结果</th><th>归属站号</th><th>待补齐站号</th><th>更正原站号</th></tr>
          </thead>
          <tbody>
            <tr v-for="sample in activeSheet.samples" :key="sample.sample_id"
                :data-testid="`sheet-sample-${sample.sample_id}`" :data-status="sample.status">
              <td>{{ sample.sample_title }}</td>
              <td>{{ sample.site_label }}</td>
              <td>{{ sample.original_code || '—' }}</td>
              <td>
                <span :class="sample.status === '已确认' ? 'tag-ok' : 'tag-warn'">{{ sample.status }}</span>
                <div class="muted">{{ sample.reason }}</div>
              </td>
              <td>{{ sample.site_code || '—' }}</td>
              <td>{{ sample.pending_site_codes.join('、') || '—' }}</td>
              <td>
                <div class="row-actions">
                  <input v-model="codeDrafts[sample.sample_id]" :data-testid="`code-input-${sample.sample_id}`"
                         placeholder="如 BW-01" class="mini-input" />
                  <button class="link" type="button" :data-testid="`code-submit-${sample.sample_id}`"
                          @click="submitCode(sample.sample_id)">
                    更正
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>

        <div class="page-actions">
          <button class="btn" type="button" data-testid="sheet-retry-submit" :disabled="reportSubmitting"
                  @click="retryFromSheet">
            从核对单重试提交
          </button>
        </div>

        <div v-if="activeSheet.receipts?.length" class="receipt-list" data-testid="sheet-receipts">
          <h4>受理回查</h4>
          <p v-for="receipt in activeSheet.receipts" :key="receipt.submission_id" class="receipt-row"
             :data-testid="`sheet-receipt-${receipt.submission_id}`">
            第 {{ receipt.attempt }} 次 · {{ receipt.stage }} ·
            {{ receipt.accepted ? `计入站号 ${receipt.site_codes.join('、')}` : `待补齐 ${receipt.pending_site_codes.join('、')}` }}
            · {{ receipt.created_at }}
          </p>
        </div>
      </div>
    </section>

    <!-- 报告证据受理 -->
    <section class="panel" data-testid="report-evidence">
      <header class="panel-head">
        <h3>评价报告采样证据受理</h3>
        <span class="panel-desc">
          报告员按核对单核对所选样本；未确认的样本保留草稿并列出要补齐的站号，受理后的站号冻结进报告依据。
        </span>
      </header>

      <form class="filter-bar" @submit.prevent="loadReport">
        <label class="filter-item">
          <span>报告档案</span>
          <select v-model.number="reportId" data-testid="report-select">
            <option v-for="report in reports" :key="report.id" :value="Number(report.id)">
              #{{ report.id }} {{ report['报告标题'] }}（{{ report['监测周期'] }}）
            </option>
          </select>
        </label>
        <label class="filter-item">
          <span>站点核对单</span>
          <select v-model.number="reportSheetId" data-testid="report-sheet-select">
            <option v-for="sheet in reportSheets" :key="sheet.id" :value="Number(sheet.id)">
              #{{ sheet.id }} {{ sheet.title }}（第 {{ sheet.revision }} 版）
            </option>
          </select>
        </label>
        <button class="btn" type="submit" data-testid="report-load">读取报告</button>
      </form>

      <div v-if="reportView" class="report-panel" data-testid="report-panel">
        <p class="muted">
          报告状态：{{ reportView.report.status }} · 草稿：{{ reportView.draft.status }} ·
          已受理 {{ reportView.accepted_count }} 次
        </p>

        <div class="checkbox-grid" data-testid="report-sample-picker">
          <span class="picker-label">勾选纳入本次提交的样本</span>
          <label v-for="sample in reportSamples" :key="sample.sample_id" class="checkbox-item">
            <input v-model="reportSampleIds" type="checkbox" :value="sample.sample_id"
                   :data-testid="`report-sample-${sample.sample_id}`" />
            {{ sample.sample_title }}
            <em v-if="sample.original_code">（原站号 {{ sample.original_code }}）</em>
            <span :class="sample.status === '已确认' ? 'tag-ok' : 'tag-warn'">{{ sample.status }}</span>
          </label>
        </div>

        <div class="page-actions">
          <button class="btn" type="button" data-testid="report-save-draft" @click="saveDraft">保存草稿勾选</button>
          <button class="btn primary" type="button" data-testid="report-submit" :disabled="reportSubmitting"
                  @click="submitReport">
            {{ reportSubmitting ? '提交中…' : '提交报告（证据受理）' }}
          </button>
          <button class="btn ghost" type="button" data-testid="report-query" @click="querySubmission">
            回查第一次提交是否受理
          </button>
        </div>

        <div v-if="submissionView" class="receipt-box" data-testid="submission-view">
          <p>
            <strong>受理阶段：</strong>
            <span :data-testid="'submission-stage'">{{ submissionView.latest?.stage || '尚未提交' }}</span>
            <template v-if="submissionView.latest">
              · 第 {{ submissionView.latest.attempt }} 次提交 ·
              {{ submissionView.latest.accepted ? '已受理' : '未受理' }}
            </template>
          </p>
          <p v-if="submissionView.first" data-testid="submission-first">
            第一次提交：{{ submissionView.first.accepted ? '已受理' : '未受理' }}，
            计入站号：{{ submissionView.first.site_codes.join('、') || '—' }}，
            样本：{{ submissionView.first.sample_ids.join('、') || '—' }}
          </p>
          <p v-if="submissionView.latest?.pending_site_codes?.length" class="error-text" data-testid="submission-pending">
            待补齐站号：{{ submissionView.latest.pending_site_codes.join('、') }}
          </p>
          <table class="data-table" v-if="submissionView.attempts.length">
            <thead><tr><th>尝试</th><th>幂等键</th><th>阶段</th><th>站号</th><th>时间</th></tr></thead>
            <tbody>
              <tr v-for="attempt in submissionView.attempts" :key="attempt.submission_id"
                  :data-testid="`attempt-${attempt.submission_id}`">
                <td>{{ attempt.attempt }}</td>
                <td class="mono">{{ attempt.idempotency_key }}</td>
                <td>{{ attempt.stage }}</td>
                <td>{{ attempt.site_codes.join('、') || '—' }}</td>
                <td>{{ attempt.created_at }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="reportView.evidence.length" class="evidence-list" data-testid="report-evidence-snapshots">
          <h4>报告已冻结的采样证据</h4>
          <table class="data-table">
            <thead><tr><th>样本</th><th>样本编号</th><th>当时站号</th><th>站名</th><th>来源</th><th>冻结时间</th></tr></thead>
            <tbody>
              <tr v-for="item in reportView.evidence" :key="item.id" :data-testid="`evidence-${item.sample_id}-${item.site_code}`">
                <td>{{ item.sample_title }}</td>
                <td>{{ item.sample_code }}</td>
                <td>{{ item.site_code }}</td>
                <td>{{ item.site_name }}</td>
                <td>{{ item.source }}</td>
                <td>{{ item.created_at }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { listEntries, runAction } from '@/api/backend-service'
import {
  addStationAlias,
  correctSampleCode,
  createVerificationSheet,
  getReportEvidence,
  getSubmissionStatus,
  getVerificationSheet,
  listEvidenceSamples,
  listEvidenceStations,
  listVerificationSheets,
  registerStation,
  renameStation,
  saveDraftSamples,
  type EvidenceSample,
  type EvidenceStation,
  type ReportEvidenceView,
  type ResolvedSample,
  type SubmissionOverview,
  type VerificationSheet,
} from '@/api/evidence-service'
import type { EntryRow } from '@/data/types'

const period = ref('2026-06~2026-08')
const stations = ref<EvidenceStation[]>([])
const samples = ref<EvidenceSample[]>([])
const sheets = ref<VerificationSheet[]>([])
const reports = ref<EntryRow[]>([])
const activeSheet = ref<(VerificationSheet & { samples?: ResolvedSample[] }) | null>(null)
const codeDrafts = ref<Record<number, string>>({})

const message = ref('')
const errorMessage = ref('')

const sheetTitle = ref('')
const sheetStationCodes = ref<string[]>([])
const sheetCreating = ref(false)

const renameTarget = ref<EvidenceStation | null>(null)
const renameValue = ref('')
const renameReason = ref('')
const aliasTarget = ref<EvidenceStation | null>(null)
const aliasValue = ref('')
const aliasNote = ref('')
const newStation = ref({ code: '', name: '', area: '', aliases: '' })

const reportId = ref<number | null>(null)
const reportSheetId = ref<number | null>(null)
const reportView = ref<ReportEvidenceView | null>(null)
const reportSampleIds = ref<number[]>([])
const reportSubmitting = ref(false)
const submissionView = ref<SubmissionOverview | null>(null)

const periodStations = computed(() => stations.value)

const reportSheets = computed(() => {
  const current = reportView.value
  if (!current) {
    return sheets.value.filter((sheet) => sheet.period === period.value)
  }
  const periodOfReport = String(current.report['监测周期'] ?? '')
  return sheets.value.filter((sheet) => !periodOfReport || sheet.period === periodOfReport)
})

const reportSamples = computed<ResolvedSample[]>(() => {
  if (!reportSheetId.value) return []
  const sheet = sheets.value.find((item) => Number(item.id) === Number(reportSheetId.value))
  return sheet?.samples ?? []
})

function flash(text: string) {
  message.value = text
  errorMessage.value = ''
}

function fail(error: unknown, fallback: string) {
  errorMessage.value = error instanceof Error ? error.message : fallback
  message.value = ''
}

async function reloadStations() {
  stations.value = await listEvidenceStations()
}

async function reloadSamples() {
  samples.value = await listEvidenceSamples(period.value)
}

async function reloadSheets() {
  sheets.value = await listVerificationSheets()
  if (activeSheet.value) {
    activeSheet.value = await getVerificationSheet(activeSheet.value.id)
  }
}

async function reloadAll() {
  errorMessage.value = ''
  try {
    await Promise.all([reloadStations(), reloadSamples(), reloadSheets()])
    if (!sheetStationCodes.value.length) {
      sheetStationCodes.value = stations.value.map((station) => station.site_code)
    }
  } catch (error) {
    fail(error, '取证工作台数据读取失败')
  }
}

async function loadReports() {
  const payload = await listEntries('assessment_report')
  reports.value = payload.items
  if (!reportId.value && reports.value.length) {
    const draft = reports.value.find((row) => row.status === '编写中')
    reportId.value = Number((draft ?? reports.value[0]).id)
  }
}

function openRename(station: EvidenceStation) {
  renameTarget.value = station
  renameValue.value = station.site_name
  renameReason.value = ''
}

async function submitStation() {
  try {
    const result = await registerStation({
      site_code: newStation.value.code.trim(),
      site_name: newStation.value.name.trim(),
      area: newStation.value.area.trim(),
      aliases: newStation.value.aliases.split(/[、,，\s]+/).filter(Boolean),
      operator: '监测工程师',
    })
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    newStation.value = { code: '', name: '', area: '', aliases: '' }
    await reloadAll()
  } catch (error) {
    fail(error, '站点登记失败')
  }
}

async function submitRename() {
  if (!renameTarget.value) return
  try {
    const result = await renameStation(renameTarget.value.id, renameValue.value, renameReason.value, '监测工程师')
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    renameTarget.value = null
    await reloadAll()
  } catch (error) {
    fail(error, '站点更名失败')
  }
}

function openAlias(station: EvidenceStation) {
  aliasTarget.value = station
  aliasValue.value = ''
  aliasNote.value = ''
}

async function submitAlias() {
  if (!aliasTarget.value) return
  try {
    const result = await addStationAlias(aliasTarget.value.id, aliasValue.value, aliasNote.value, '监测工程师')
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    aliasTarget.value = null
    await reloadAll()
  } catch (error) {
    fail(error, '旧站名归并失败')
  }
}

async function submitSheet() {
  sheetCreating.value = true
  try {
    const result = await createVerificationSheet({
      period: period.value,
      title: sheetTitle.value || undefined,
      station_codes: sheetStationCodes.value,
      operator: '监测工程师',
    })
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    sheetTitle.value = ''
    await reloadSheets()
    if (result.sheet) await selectSheet(result.sheet.id)
  } catch (error) {
    fail(error, '核对单建立失败')
  } finally {
    sheetCreating.value = false
  }
}

async function selectSheet(sheetId: number) {
  try {
    activeSheet.value = await getVerificationSheet(sheetId)
    codeDrafts.value = {}
    // 核对台也关心该核对单上的报告受理情况；带上当前报告一起回查。
    if (reportId.value) {
      reportSheetId.value = sheetId
      reportView.value = null
      submissionView.value = await getSubmissionStatus(Number(reportId.value), sheetId)
    }
  } catch (error) {
    fail(error, '核对单读取失败')
  }
}

async function retryFromSheet() {
  if (!activeSheet.value || !reportId.value) {
    errorMessage.value = '请先在下方选择报告档案，再从核对单重试'
    return
  }
  try {
    // 核对台重试沿用报告草稿勾选的样本；没有草稿时才用整张核对单。
    const view = await getReportEvidence(Number(reportId.value))
    reportView.value = view
    const draftSamples = view.draft.selected_samples ?? []
    reportSheetId.value = activeSheet.value.id
    reportSampleIds.value = draftSamples.length ? [...draftSamples] : [...activeSheet.value.sample_ids]
    await submitReport()
    activeSheet.value = await getVerificationSheet(activeSheet.value.id)
  } catch (error) {
    fail(error, '从核对单重试失败')
  }
}

async function submitCode(sampleId: number) {
  const code = (codeDrafts.value[sampleId] ?? '').trim()
  if (!code) {
    errorMessage.value = '请先填写要更正到的原站号'
    return
  }
  try {
    const result = await correctSampleCode(sampleId, code, '核对单复核更正', '监测工程师')
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    await reloadSheets()
  } catch (error) {
    fail(error, '原站号更正失败')
  }
}

async function loadReport() {
  if (!reportId.value) return
  try {
    const view = await getReportEvidence(Number(reportId.value))
    reportView.value = view
    const preferredSheet = view.sheets.find((sheet) => sheet.pending_count !== undefined)
      ?? view.sheets[0]
    if (preferredSheet) reportSheetId.value = Number(preferredSheet.id)
    reportSampleIds.value = [...view.draft.selected_samples]
    submissionView.value = null
    await reloadSheets()
    errorMessage.value = ''
  } catch (error) {
    fail(error, '报告取证视图读取失败')
  }
}

async function saveDraft() {
  if (!reportId.value) return
  try {
    const result = await saveDraftSamples(Number(reportId.value), reportSampleIds.value)
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    await loadReport()
    reportSampleIds.value = [...(reportView.value?.draft.selected_samples ?? reportSampleIds.value)]
  } catch (error) {
    fail(error, '草稿样本保存失败')
  }
}

async function submitReport() {
  if (!reportId.value || !reportSheetId.value) {
    errorMessage.value = '请先选择报告和站点核对单'
    return
  }
  reportSubmitting.value = true
  try {
    // 提交报告动作本身会先走证据受理；未确认样本会被退回并保留草稿。
    const payload = await runAction('assessment_report', Number(reportId.value), '提交报告', {
      sheet_id: reportSheetId.value,
      sample_ids: reportSampleIds.value,
      operator: '报告员',
    })
    if (payload.ok) {
      flash(payload.message)
    } else {
      message.value = ''
      errorMessage.value = payload.message
    }
    const overview = payload.context as unknown as SubmissionOverview | undefined
    await loadReport()
    submissionView.value = overview ?? null
  } catch (error) {
    // 应答中断时请求可能已经受理：用回查接口确认第一次提交结果。
    fail(error, '提交应答中断，已自动回查受理记录')
    await querySubmission()
  } finally {
    reportSubmitting.value = false
  }
}

async function querySubmission() {
  if (!reportId.value) return
  const sheetId = reportSheetId.value
    ?? reportView.value?.sheets[0]?.id
  if (!sheetId) return
  try {
    submissionView.value = await getSubmissionStatus(Number(reportId.value), Number(sheetId))
    message.value = '已回查受理记录'
    errorMessage.value = ''
  } catch (error) {
    fail(error, '受理记录回查失败')
  }
}

onMounted(async () => {
  try {
    await Promise.all([reloadAll(), loadReports()])
    await loadReport()
  } catch (error) {
    fail(error, '取证工作台初始化失败')
  }
})
</script>

<style scoped>
.panel { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; margin-bottom: 18px; }
.panel-head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
.panel-head h3 { margin: 0 0 8px; font-size: 15px; }
.panel-desc { color: #64748b; font-size: 12px; }
.notice { padding: 8px 12px; background: #e8f5e9; color: #256029; border-radius: 6px; font-size: 13px; }
.inline-field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #64748b; }
.inline-field input { padding: 6px 8px; border: 1px solid var(--border); border-radius: 6px; }
.inline-form { display: flex; gap: 10px; align-items: flex-end; flex-wrap: wrap; margin-top: 10px; padding: 10px; background: #f8fafc; border-radius: 8px; }
.checkbox-grid { display: flex; flex-wrap: wrap; gap: 6px 16px; margin: 10px 0; font-size: 13px; }
.picker-label { flex-basis: 100%; color: #64748b; font-size: 12px; }
.checkbox-item { display: flex; align-items: center; gap: 6px; }
.sheet-detail { margin-top: 16px; border-top: 1px dashed var(--border); padding-top: 12px; }
.mini-input { width: 90px; padding: 4px 6px; border: 1px solid var(--border); border-radius: 4px; font-size: 12px; }
.tag-ok { display: inline-block; padding: 1px 6px; border-radius: 4px; background: #e8f5e9; color: #256029; font-size: 12px; }
.tag-warn { display: inline-block; padding: 1px 6px; border-radius: 4px; background: #fef3e2; color: #b45309; font-size: 12px; }
.muted { color: #64748b; font-size: 12px; }
.mono { font-family: monospace; font-size: 11px; color: #475569; }
.receipt-list { margin-top: 12px; }
.receipt-row { margin: 2px 0; font-size: 12px; color: #334155; }
.report-panel { margin-top: 12px; }
.receipt-box { margin-top: 12px; padding: 10px 12px; background: #f8fafc; border: 1px solid var(--border); border-radius: 8px; font-size: 13px; }
.evidence-list { margin-top: 16px; }
.page-actions { display: flex; gap: 8px; align-items: flex-end; flex-wrap: wrap; }
</style>
