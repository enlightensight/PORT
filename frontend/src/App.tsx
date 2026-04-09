import { Outlet, Link, useLocation } from 'react-router-dom'

export default function App() {
  const location = useLocation()

  return (
    <div className="h-full flex flex-col">
      <nav className="h-10 bg-port-panel border-b border-port-border flex items-center px-4 gap-6 shrink-0">
        <span className="text-sm font-bold text-port-accent tracking-wide">JNPT PORT TRACKING</span>
        <Link
          to="/"
          className={`text-xs font-medium px-2 py-1 rounded ${
            location.pathname === '/' ? 'bg-port-accent/20 text-port-accent' : 'text-gray-400 hover:text-white'
          }`}
        >
          Live Dashboard
        </Link>
        <Link
          to="/replay"
          className={`text-xs font-medium px-2 py-1 rounded ${
            location.pathname === '/replay' ? 'bg-port-accent/20 text-port-accent' : 'text-gray-400 hover:text-white'
          }`}
        >
          Historical Replay
        </Link>
        <Link
          to="/jobs"
          className={`text-xs font-medium px-2 py-1 rounded ${
            location.pathname === '/jobs' ? 'bg-amber-500/20 text-amber-400' : 'text-gray-400 hover:text-white'
          }`}
        >
          📋 Job Tracking
        </Link>
        <Link
          to="/admin"
          className={`text-xs font-medium px-2 py-1 rounded ${
            location.pathname === '/admin' ? 'bg-port-accent/20 text-port-accent' : 'text-gray-400 hover:text-white'
          }`}
        >
          Admin
        </Link>
        <Link
          to="/mapping-admin"
          className={`text-xs font-medium px-2 py-1 rounded ${
            location.pathname === '/mapping-admin' ? 'bg-emerald-500/20 text-emerald-400' : 'text-gray-400 hover:text-white'
          }`}
        >
          ✏️ Terminal Mapper
        </Link>
      </nav>
      <div className="flex-1 overflow-hidden">
        <Outlet />
      </div>
    </div>
  )
}
