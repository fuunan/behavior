import { spawnSync } from 'node:child_process'

export function prepareDatabase(projectRoot: string, databaseUrl: string) {
  const result = spawnSync(
    process.platform === 'win32' ? 'python' : 'python3',
    [
      '-m',
      'scripts.database_migration',
      'upgrade',
      '--database-url',
      databaseUrl,
    ],
    {
      cwd: projectRoot,
      encoding: 'utf8',
    },
  )
  if (result.status !== 0) {
    throw new Error(
      `Unable to prepare browser test database: ${result.stderr || result.stdout}`,
    )
  }
}
