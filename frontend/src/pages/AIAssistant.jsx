import EmployeeChat from '../components/EmployeeChat'
import PageExport from '../components/PageExport'

export default function AIAssistant() {
  return (
    <section className="assistant-page">
      <div className="assistant-toolbar">
        <PageExport />
      </div>
      <div data-export-target>
        <EmployeeChat standalone />
      </div>
    </section>
  )
}
