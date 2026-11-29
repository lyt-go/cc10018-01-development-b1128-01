import { request } from './client'

/** 取证工作台：站点核对单、旧站名归并、报告采样证据受理。 */

export type EvidenceStation = {
  id: number
  site_code: string
  site_name: string
  aliases: string[]
  area: string
  status: string
  enabled_at: string
  disabled_at: string
  history: { 事件: string; 日期: string; 说明: string }[]
  note: string
}

export type ResolvedSample = {
  sample_id: number
  sample_code: string
  sample_title: string
  site_label: string
  original_code: string
  period: string
  status: '已确认' | '待核对'
  site_code: string
  site_name: string
  pending_site_codes: string[]
  reason: string
}

export type EvidenceSample = {
  sample_id: number
  sample_code: string
  sample_title: string
  site_label: string
  original_code: string
  period: string
  status: string
}

export type VerificationSheet = {
  id: number
  period: string
  title: string
  station_codes: string[]
  sample_ids: number[]
  revision: number
  status: string
  created_at?: string
  updated_at?: string
  created_by?: string
  samples?: ResolvedSample[]
  confirmed_count?: number
  pending_count?: number
  pending_site_codes?: string[]
  receipts?: SubmissionReceipt[]
  accepted_receipt?: SubmissionReceipt | null
}

export type SubmissionReceipt = {
  submission_id: number
  idempotency_key: string
  report_id: number
  sheet_id: number
  sheet_revision: number
  attempt: number
  accepted: boolean
  stage: string
  message: string
  sample_ids: number[]
  evidence: {
    sample_id: number
    sample_code: string
    sample_title: string
    site_code: string
    site_name: string
    original_code: string
    period: string
  }[]
  site_codes: string[]
  pending_site_codes: string[]
  pending_samples: {
    sample_id: number
    sample_title: string
    site_label: string
    original_code: string
    reason: string
    pending_site_codes: string[]
  }[]
  operator: string
  created_at: string
  replayed?: boolean
}

export type SubmissionOverview = {
  idempotency_key: string
  first: SubmissionReceipt | null
  latest: SubmissionReceipt | null
  accepted: SubmissionReceipt | null
  attempts: SubmissionReceipt[]
}

export type ReportDraft = {
  id: number | null
  report_id: number
  report_title: string
  monitoring_period: string
  status: string
  selected_samples: number[]
  accepted_evidence: SubmissionReceipt['evidence']
  created_at: string | null
  updated_at: string | null
}

export type ReportEvidenceView = {
  report: Record<string, unknown> & { id: number; status: string; 报告状态?: string }
  draft: ReportDraft
  sheets: VerificationSheet[]
  evidence: {
    id: number
    report_id: number
    report_title: string
    monitoring_period: string
    site_code: string
    site_name: string
    sample_id: number
    sample_code: string
    sample_title: string
    source: string
    created_at: string
  }[]
  submissions: SubmissionReceipt[]
  accepted_count: number
}

async function json<T>(response: Response, fallback: string): Promise<T> {
  if (!response.ok) throw new Error(`${fallback}（接口返回 ${response.status}）`)
  return (await response.json()) as T
}

export async function listEvidenceStations(): Promise<EvidenceStation[]> {
  const payload = await json<{ items: EvidenceStation[] }>(
    await request('/api/evidence/stations'), '站点目录读取失败')
  return payload.items
}

export async function registerStation(values: {
  site_code: string
  site_name: string
  area: string
  aliases?: string[]
  station_type?: string
  operator?: string
}): Promise<{ ok: boolean; message: string; station: EvidenceStation | null }> {
  return await json(
    await request('/api/evidence/stations', {
      method: 'POST',
      body: JSON.stringify(values),
    }),
    '站点登记失败',
  )
}

export async function listEvidenceSamples(period?: string): Promise<EvidenceSample[]> {
  const query = period ? `?period=${encodeURIComponent(period)}` : ''
  const payload = await json<{ items: EvidenceSample[] }>(
    await request(`/api/evidence/samples${query}`), '水样目录读取失败')
  return payload.items
}

export async function listVerificationSheets(period?: string): Promise<VerificationSheet[]> {
  const query = period ? `?period=${encodeURIComponent(period)}` : ''
  const payload = await json<{ items: VerificationSheet[] }>(
    await request(`/api/evidence/sheets${query}`), '核对单读取失败')
  return payload.items
}

export async function getVerificationSheet(sheetId: number): Promise<VerificationSheet> {
  const payload = await json<{ sheet: VerificationSheet }>(
    await request(`/api/evidence/sheets/${sheetId}`), '核对单读取失败')
  return payload.sheet
}

export async function createVerificationSheet(values: {
  period: string
  title?: string
  station_codes: string[]
  sample_ids?: number[]
  operator?: string
}): Promise<{ ok: boolean; message: string; sheet: VerificationSheet | null }> {
  return await json(
    await request('/api/evidence/sheets', {
      method: 'POST',
      body: JSON.stringify(values),
    }),
    '核对单提交失败',
  )
}

export async function updateVerificationSheet(
  sheetId: number,
  values: { period?: string; station_codes?: string[]; sample_ids?: number[]; title?: string },
): Promise<{ ok: boolean; message: string; sheet: VerificationSheet | null }> {
  return await json(
    await request(`/api/evidence/sheets/${sheetId}`, {
      method: 'PATCH',
      body: JSON.stringify(values),
    }),
    '核对单更新失败',
  )
}

export async function getReportEvidence(reportId: number): Promise<ReportEvidenceView> {
  return await json(
    await request(`/api/evidence/reports/${reportId}`), '报告取证视图读取失败')
}

export async function saveDraftSamples(
  reportId: number,
  sampleIds: number[],
): Promise<{ ok: boolean; message: string; draft: ReportDraft | null }> {
  return await json(
    await request(`/api/evidence/reports/${reportId}/draft/samples`, {
      method: 'PUT',
      body: JSON.stringify({ sample_ids: sampleIds }),
    }),
    '草稿样本保存失败',
  )
}

export async function getSubmissionStatus(
  reportId: number,
  sheetId: number,
  submissionKey?: string,
): Promise<SubmissionOverview> {
  const params = new URLSearchParams({ sheet_id: String(sheetId) })
  if (submissionKey) params.set('submission_key', submissionKey)
  return await json(
    await request(`/api/evidence/reports/${reportId}/submission?${params.toString()}`),
    '受理记录读取失败',
  )
}

export async function correctSampleCode(
  sampleId: number,
  originalCode: string,
  reason = '',
  operator = '',
): Promise<{ ok: boolean; message: string; sample: EvidenceSample | null }> {
  return await json(
    await request(`/api/evidence/samples/${sampleId}/original-code`, {
      method: 'POST',
      body: JSON.stringify({ original_code: originalCode, reason, operator }),
    }),
    '原站号更正失败',
  )
}

export async function renameStation(
  stationId: number,
  newName: string,
  reason = '',
  operator = '',
): Promise<{ ok: boolean; message: string; station: EvidenceStation | null }> {
  return await json(
    await request(`/api/evidence/stations/${stationId}/rename`, {
      method: 'POST',
      body: JSON.stringify({ new_name: newName, reason, operator }),
    }),
    '站点更名失败',
  )
}

export async function addStationAlias(
  stationId: number,
  alias: string,
  note = '',
  operator = '',
): Promise<{ ok: boolean; message: string; station: EvidenceStation | null }> {
  return await json(
    await request(`/api/evidence/stations/${stationId}/aliases`, {
      method: 'POST',
      body: JSON.stringify({ alias, note, operator }),
    }),
    '旧站名归并失败',
  )
}
