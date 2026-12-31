import type { ReactElement } from 'react';

export function Table({ head, rows }: { head: string[]; rows: (string | number)[][] }): ReactElement {
  return (
    <table className="w-full text-left tabular-nums">
      <thead>
        <tr>
          {head.map((name) => (
            <th key={name} className="border-b py-1.5 pr-4 font-medium">
              {name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.join('|')}>
            {row.map((cell, column) => (
              <td key={head[column]} className="border-b py-1.5 pr-4">
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
