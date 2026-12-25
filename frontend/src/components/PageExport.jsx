import { useEffect, useRef, useState } from 'react'

function getFilename(root, extension) {
  const heading = root.dataset.exportTitle
    || root.querySelector('h1')?.textContent?.trim()
    || 'Leave_Portal'
  const slug = heading
    .replace(/[^\w -]/g, '')
    .trim()
    .replace(/\s+/g, '_')
    .slice(0, 60) || 'Leave_Portal'
  return `${slug}.${extension}`
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function getExportRoot() {
  return document.querySelector('[data-export-target]') ?? document.querySelector('[data-export-root]')
}

function getTableExportRoot() {
  return document.querySelector('[data-export-root]') ?? getExportRoot()
}

async function capturePage(root) {
  const html2canvas = (await import('html2canvas')).default
  const width = root.scrollWidth
  const height = root.scrollHeight
  const scale = Math.min(2, 12000 / Math.max(width, height))
  return html2canvas(root, {
    backgroundColor: '#ffffff',
    height,
    scale: Math.max(0.5, scale),
    useCORS: true,
    windowHeight: Math.max(window.innerHeight, height),
    windowWidth: Math.max(window.innerWidth, width),
    ignoreElements: (element) => Boolean(
      element.closest(
        'button:not(.calendar-event):not(.timeline-event-bar):not(.timeline-request-label), input, select, textarea, form, [data-export-ignore], .toast, .alert, .app-toast, .notification-menu, .chat-heading-actions, .calendar-modal-backdrop',
      ),
    ),
  })
}

function tableToCsv(root) {
  const filteredExportTables = Array.from(root.querySelectorAll('table[data-export-csv]'))
  const filteredSections = new Set(
    filteredExportTables.map((table) => table.closest('section')).filter(Boolean),
  )
  const tables = Array.from(root.querySelectorAll('table')).filter((table) => (
    table.matches('[data-export-csv]')
    || (!table.hidden && !filteredSections.has(table.closest('section')))
  ))
  if (!tables.length) throw new Error('There are no structured records to export on this page.')
  const csvRows = []

  for (const [tableIndex, table] of tables.entries()) {
    if (tableIndex > 0) csvRows.push([])
    const tableLabel = table.closest('section')?.querySelector('h2')?.textContent?.trim()
    if (tableLabel) csvRows.push([tableLabel])

    const tableRows = Array.from(table.rows)
    if (!tableRows.length) continue
    const headers = Array.from(tableRows[0].cells)
    const includedColumns = headers
      .map((cell, index) => ({ index, label: cell.innerText.trim() }))
      .filter(({ label }) => label && !/^(actions?|select)$/i.test(label))
    csvRows.push(includedColumns.map(({ label }) => label))

    for (const row of tableRows.slice(1)) {
      csvRows.push(includedColumns.map(({ index }) => (
        row.cells[index]?.innerText.replace(/\s+/g, ' ').trim() ?? ''
      )))
    }
  }

  const content = csvRows
    .map((row) => row.map((value) => `"${String(value).replace(/"/g, '""')}"`).join(','))
    .join('\r\n')
  downloadBlob(
    new Blob(['\uFEFF', content], { type: 'text/csv;charset=utf-8' }),
    getFilename(root, 'csv'),
  )
}

async function downloadPdf(canvas, filename) {
  const { jsPDF } = await import('jspdf')
  const pdf = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' })
  const margin = 10
  const pageWidth = pdf.internal.pageSize.getWidth() - margin * 2
  const pageHeight = pdf.internal.pageSize.getHeight() - margin * 2
  const segmentHeight = Math.floor(pageHeight * canvas.width / pageWidth)
  const pageCount = Math.ceil(canvas.height / segmentHeight)

  for (let page = 0; page < pageCount; page += 1) {
    if (page > 0) pdf.addPage()
    const sourceY = page * segmentHeight
    const height = Math.min(segmentHeight, canvas.height - sourceY)
    const segment = document.createElement('canvas')
    segment.width = canvas.width
    segment.height = height
    const context = segment.getContext('2d')
    if (!context) throw new Error('Your browser could not prepare the PDF export.')
    context.drawImage(canvas, 0, sourceY, canvas.width, height, 0, 0, canvas.width, height)
    pdf.addImage(
      segment.toDataURL('image/jpeg', 0.92),
      'JPEG',
      margin,
      margin,
      pageWidth,
      height * pageWidth / canvas.width,
    )
  }
  pdf.save(filename)
}

export default function PageExport() {
  const menuRef = useRef(null)
  const [menuOpen, setMenuOpen] = useState(false)
  const [isExporting, setIsExporting] = useState(false)
  const [hasTables, setHasTables] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    function closeMenu(event) {
      if (!menuRef.current?.contains(event.target)) setMenuOpen(false)
      if (event.key === 'Escape') setMenuOpen(false)
    }
    document.addEventListener('mousedown', closeMenu)
    document.addEventListener('keydown', closeMenu)
    return () => {
      document.removeEventListener('mousedown', closeMenu)
      document.removeEventListener('keydown', closeMenu)
    }
  }, [])

  async function exportImage(format) {
    const root = getExportRoot()
    if (!root || isExporting) return
    setError('')
    setMenuOpen(false)
    setIsExporting(true)
    try {
      const canvas = await capturePage(root)
      const filename = getFilename(root, format === 'png' ? 'png' : 'pdf')
      if (format === 'png') {
        canvas.toBlob((blob) => {
          if (!blob) {
            setError('Your browser could not create the image export.')
          } else {
            try {
              downloadBlob(blob, filename)
            } catch (exportError) {
              setError(exportError.message || 'Unable to download the image export.')
            }
          }
          setIsExporting(false)
        }, 'image/png')
      } else {
        await downloadPdf(canvas, filename)
        setIsExporting(false)
      }
    } catch (exportError) {
      setError(exportError.message || 'Unable to export this page.')
      setIsExporting(false)
    }
  }

  return (
    <div className="app-export-controls" ref={menuRef}>
      <button
        aria-expanded={menuOpen}
        aria-haspopup="menu"
        className="btn btn-sm btn-outline-secondary page-export-button"
        disabled={isExporting}
        onClick={() => {
          setHasTables(Boolean(getTableExportRoot()?.querySelector('table')))
          setMenuOpen((open) => !open)
        }}
        type="button"
      >
        <svg aria-hidden="true" className="page-export-icon" fill="none" viewBox="0 0 18 18">
          <path d="M9 2.5v9m0 0 3.5-3.5M9 11.5 5.5 8M3 12v3h12v-3" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.5" />
        </svg>
        {isExporting ? 'Preparing export…' : 'Export'}
      </button>
      {menuOpen && (
        <div className="app-export-menu" role="menu">
          <button onClick={() => exportImage('png')} role="menuitem" type="button">Export as PNG</button>
          <button onClick={() => exportImage('pdf')} role="menuitem" type="button">Export as PDF</button>
          {hasTables && (
            <button
              onClick={() => {
                const root = getTableExportRoot()
                setError('')
                setMenuOpen(false)
                try {
                  if (!root) throw new Error('The page content is not available to export.')
                  tableToCsv(root)
                } catch (exportError) {
                  setError(exportError.message || 'Unable to export these records.')
                }
              }}
              role="menuitem"
              type="button"
            >
              Export records as CSV
            </button>
          )}
        </div>
      )}
      {error && <span className="app-export-error" role="alert">{error}</span>}
    </div>
  )
}
