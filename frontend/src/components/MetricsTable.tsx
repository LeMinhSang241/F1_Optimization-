import { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, Columns3, Download, Search } from 'lucide-react';
import { usePersisted } from '../hooks';
import { finite, type JsonRecord } from '../types';
import { Empty, valueText } from './ui';
export interface Column {
  key: string;
  label?: string;
}
export function MetricsTable({
  rows,
  columns,
  viewId,
  onSelect,
  selectedId,
  empty = 'No records in this artifact.',
}: {
  rows: JsonRecord[];
  columns?: Column[];
  viewId: string;
  onSelect?: (row: JsonRecord) => void;
  selectedId?: string;
  empty?: string;
}) {
  const inferred = useMemo<Column[]>(
    () =>
      columns ??
      Array.from(new Set(rows.flatMap((row) => Object.keys(row))))
        .filter((key) => !['replay', 'manifest', 'history'].includes(key))
        .map((key) => ({ key })),
    [columns, rows],
  );
  const [visible, setVisible] = usePersisted<string[]>(`apex:columns:${viewId}`, []);
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('all');
  const [sort, setSort] = useState<{ key: string; desc: boolean }>({ key: '', desc: false });
  const [page, setPage] = useState(0);
  const [limit, setLimit] = useState(15);
  const [showColumns, setShowColumns] = useState(false);
  const keys = visible.length
    ? inferred.filter((column) => visible.includes(column.key))
    : inferred.slice(0, 9);
  const statuses = Array.from(
    new Set(
      rows.map((row) => row.status).filter((value): value is string => typeof value === 'string'),
    ),
  );
  const filtered = useMemo(() => {
    const found = rows.filter(
      (row) =>
        (status === 'all' || row.status === status) &&
        (!query ||
          Object.values(row).some((value) =>
            valueText(value).toLowerCase().includes(query.toLowerCase()),
          )),
    );
    if (sort.key)
      found.sort((left, right) => {
        const a = left[sort.key],
          b = right[sort.key];
        if (a == null) return 1;
        if (b == null) return -1;
        return (
          (finite(a) && finite(b)
            ? a - b
            : valueText(a).localeCompare(valueText(b), undefined, { numeric: true })) *
          (sort.desc ? -1 : 1)
        );
      });
    return found;
  }, [rows, status, query, sort]);
  const pages = Math.max(1, Math.ceil(filtered.length / limit));
  const current = Math.min(page, pages - 1);
  function exportVisible() {
    const quote = (value: unknown) => `"${valueText(value).replaceAll('"', '""')}"`;
    const csv = [
      keys.map((column) => quote(column.label ?? column.key)).join(','),
      ...filtered.map((row) => keys.map((column) => quote(row[column.key])).join(',')),
    ].join('\n');
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `${viewId}-view.csv`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <div className="metrics-table">
      <div className="table-toolbar">
        <div className="search-input">
          <Search size={14} />
          <input
            aria-label="Filter table"
            placeholder="Filter records…"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setPage(0);
            }}
          />
        </div>
        {statuses.length > 0 && (
          <select
            aria-label="Filter status"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(0);
            }}
          >
            <option value="all">All statuses</option>
            {statuses.map((item) => (
              <option key={item}>{item}</option>
            ))}
          </select>
        )}
        <span className="muted table-count">
          {filtered.length} / {rows.length} records
        </span>
        <button
          className="small-button"
          onClick={() => setShowColumns(!showColumns)}
          aria-expanded={showColumns}
        >
          <Columns3 size={13} />
          Columns
        </button>
        <button className="small-button" onClick={exportVisible} disabled={!filtered.length}>
          <Download size={13} />
          View CSV
        </button>
      </div>
      {showColumns && (
        <div className="column-picker">
          {inferred.map((column) => (
            <label key={column.key}>
              <input
                type="checkbox"
                checked={keys.some((item) => item.key === column.key)}
                onChange={(event) =>
                  setVisible(
                    event.target.checked
                      ? [...keys.map((item) => item.key), column.key]
                      : keys.map((item) => item.key).filter((key) => key !== column.key),
                  )
                }
              />
              {column.label ?? column.key.replaceAll('_', ' ')}
            </label>
          ))}
          <button className="small-button" onClick={() => setVisible([])}>
            Reset view
          </button>
        </div>
      )}
      {!rows.length ? (
        <Empty title="No records yet">{empty}</Empty>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                {keys.map((column) => (
                  <th key={column.key}>
                    <button
                      onClick={() =>
                        setSort({
                          key: column.key,
                          desc: sort.key === column.key ? !sort.desc : false,
                        })
                      }
                    >
                      {column.label ?? column.key.replaceAll('_', ' ')}
                      {sort.key === column.key &&
                        (sort.desc ? <ArrowDown size={11} /> : <ArrowUp size={11} />)}
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filtered.slice(current * limit, (current + 1) * limit).map((row, index) => (
                <tr
                  key={`${String(row.id ?? index)}-${index}`}
                  className={`${onSelect ? 'selectable ' : ''}${row.id === selectedId ? 'selected' : ''}`}
                  onClick={() => onSelect?.(row)}
                  tabIndex={onSelect ? 0 : undefined}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') onSelect?.(row);
                  }}
                >
                  {keys.map((column) => (
                    <td key={column.key} title={valueText(row[column.key])}>
                      {column.key === 'status' ? (
                        <span className={`status status-${String(row[column.key])}`}>
                          <i />
                          {valueText(row[column.key])}
                        </span>
                      ) : (
                        valueText(row[column.key])
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="pagination">
        <select
          aria-label="Rows per page"
          value={limit}
          onChange={(event) => {
            setLimit(Number(event.target.value));
            setPage(0);
          }}
        >
          {[15, 30, 60, 100].map((value) => (
            <option key={value} value={value}>
              {value} / page
            </option>
          ))}
        </select>
        <span>
          {current + 1} of {pages}
        </span>
        <button
          className="small-button"
          disabled={current === 0}
          onClick={() => setPage(current - 1)}
        >
          Previous
        </button>
        <button
          className="small-button"
          disabled={current >= pages - 1}
          onClick={() => setPage(current + 1)}
        >
          Next
        </button>
      </div>
    </div>
  );
}
