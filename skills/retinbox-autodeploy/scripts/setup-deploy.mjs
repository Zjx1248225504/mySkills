#!/usr/bin/env node
/**
 * 热铁盒网页托管（Retinbox）自动部署 —— 幂等接入脚本。
 *
 * 做四件事（可重复执行，无副作用叠加）：
 *   1. 探测 Deno（要求 ≥ 2.8）
 *   2. 找密钥（--key > 环境变量 RTH_API_KEY > 当前目录 .env），**全程不回显密钥**
 *   3. 忽略规则守卫（.env 未被 git 忽略就拒绝写入，绝不「先写了再说」）
 *   4. 写 .env / .env.example，并在目标 package.json 里**只增改一个部署脚本键**
 *
 * 零依赖（只用 Node 内置模块），Node 18+（用到 global fetch 之外的仅 node: 模块，18 亦可）。
 *
 * 用法：
 *   node setup-deploy.mjs --site <site> --outdir <相对路径> [--build <scripts 键名>] [选项]
 *   node setup-deploy.mjs --help
 */

import { spawnSync } from 'node:child_process'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import process from 'node:process'
import { fileURLToPath } from 'node:url'

/* ------------------------------------------------------------------ *
 * 常量
 * ------------------------------------------------------------------ */

/** CLI 入口（官方文档口径：Deno 直接运行远程脚本，无需安装 npm 包） */
const CLI_URL = 'https://host.retiehe.com/cli'
const CLI_CMD = `deno -Ar ${CLI_URL}`
/** 要求的最低 Deno 版本（官方文档：≥ 2.8） */
const MIN_DENO = [2, 8]
/** 密钥环境变量名（官方文档：统一通过它传入） */
const KEY_NAME = 'RTH_API_KEY'
/** 默认注入的部署脚本名 */
const DEFAULT_SCRIPT_NAME = 'deploy'
/** 站点名允许的字符（同时用于防注入：它会进入 package.json 的脚本文本） */
const SITE_PATTERN = /^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*$/
/** 部署脚本名允许的字符 */
const SCRIPT_NAME_PATTERN = /^[A-Za-z0-9][A-Za-z0-9:_-]*$/

const HELP = `
热铁盒网页托管自动部署 · 接入脚本（幂等）

用法：
  node setup-deploy.mjs --site <site> --outdir <相对路径> [选项]

必填：
  --site <site>        要部署的站点。热铁盒免费域名填【子域名部分】（example.rth1.xyz → example）；
                       自有域名填完整域名。可用 \`${CLI_CMD} site list\` 核对。
  --outdir <dir>       构建产物目录，必须是【相对当前目录】的相对路径（以 / 开头或含盘符会被拒绝）。
                       monorepo 在仓库根执行时写相对仓库根的路径，例如 apps/web/dist。

可选：
  --build <script>     部署前要执行的构建脚本名（取当前目录 package.json 的 scripts 键名）。
                       例如 build 或 build:web。省略则不构建（适合纯静态站点）。
  --script-name <名>   注入的脚本名，默认 "${DEFAULT_SCRIPT_NAME}"。
  --key <KEY>          直接提供密钥（优先级最高；不会回显）。
  --cwd <dir>          目标项目目录，默认当前工作目录。
  --dry-run            只检查与打印计划，不写任何文件。
  --skip-verify        跳过「密钥有效 + 站点存在」的在线校验（离线/受限网络时用）。
  --force              目标 package.json 已有同名脚本且内容不同时，允许覆盖。
  -h, --help           显示本帮助。

典型调用：
  # monorepo：在仓库根执行，产物在子应用里
  node setup-deploy.mjs --site my-site --outdir apps/web/dist --build build:web
  # 单包项目
  node setup-deploy.mjs --site my-site --outdir dist --build build
  # 只看计划
  node setup-deploy.mjs --site my-site --outdir dist --build build --dry-run

下一步（脚本跑完后）：
  pnpm run deploy        ← 注意是 run deploy；直接 \`pnpm deploy\` 会命中 pnpm 内建同名命令
`

/* ------------------------------------------------------------------ *
 * 输出小工具（统一前缀，便于在长日志里分辨）
 * ------------------------------------------------------------------ */

const log = {
  info: (msg) => console.log(`  ${msg}`),
  ok: (msg) => console.log(`✓ ${msg}`),
  warn: (msg) => console.log(`! ${msg}`),
  fail: (msg) => console.error(`✗ ${msg}`),
  step: (msg) => console.log(`\n→ ${msg}`),
}

/** 统一的失败退出（不打印密钥，错误里只可能含来源描述） */
function abort(message, hint) {
  log.fail(message)
  if (hint) log.info(`提示：${hint}`)
  process.exit(1)
}

/* ------------------------------------------------------------------ *
 * 参数解析
 * ------------------------------------------------------------------ */

function parseArgs(argv) {
  const options = {
    site: '',
    outdir: '',
    build: '',
    scriptName: DEFAULT_SCRIPT_NAME,
    key: '',
    cwd: process.cwd(),
    dryRun: false,
    skipVerify: false,
    force: false,
    help: false,
  }

  const takesValue = new Set(['--site', '--outdir', '--build', '--script-name', '--key', '--cwd'])

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i]

    if (arg === '-h' || arg === '--help') {
      options.help = true
      continue
    }
    if (arg === '--dry-run') {
      options.dryRun = true
      continue
    }
    if (arg === '--skip-verify') {
      options.skipVerify = true
      continue
    }
    if (arg === '--force') {
      options.force = true
      continue
    }

    if (!takesValue.has(arg)) abort(`未知参数：${arg}`, '运行 --help 查看可用参数')

    const value = argv[i + 1]
    if (value === undefined || value.startsWith('--')) {
      abort(`参数 ${arg} 缺少取值`, '运行 --help 查看用法')
    }
    i += 1

    switch (arg) {
      case '--site':
        options.site = value.trim()
        break
      case '--outdir':
        options.outdir = value.trim()
        break
      case '--build':
        options.build = value.trim()
        break
      case '--script-name':
        options.scriptName = value.trim()
        break
      case '--key':
        options.key = value.trim()
        break
      case '--cwd':
        options.cwd = path.resolve(value.trim())
        break
      default:
        break
    }
  }

  return options
}

/* ------------------------------------------------------------------ *
 * 各步骤
 * ------------------------------------------------------------------ */

/** 1. 参数校验：站点名可安全进入脚本文本；产物目录必须是相对路径（平台硬约束） */
function validateOptions(options) {
  if (!options.site) abort('缺少必填参数 --site', '免费域名填子域名部分，自有域名填完整域名')
  if (!SITE_PATTERN.test(options.site)) {
    abort(`--site 取值不合法：${options.site}`, '只允许字母、数字、连字符与点（例如 my-site 或 app.example.com）')
  }

  if (!options.outdir) abort('缺少必填参数 --outdir', '写相对当前目录的产物路径，例如 dist 或 apps/web/dist')

  // 官方文档：--outdir 必须相对路径，自动部署时相对仓库根
  if (options.outdir.startsWith('/') || options.outdir.startsWith('\\')) {
    abort(`--outdir 不允许绝对路径：${options.outdir}`, '改成相对路径，例如 dist、apps/web/dist')
  }
  if (/^[A-Za-z]:/.test(options.outdir)) {
    abort(`--outdir 不允许盘符路径：${options.outdir}`, '改成相对路径，例如 dist')
  }
  if (options.outdir.split(/[\\/]/).includes('..')) {
    abort(`--outdir 不允许越出项目目录（含 ..）：${options.outdir}`, '改成项目内的相对路径')
  }

  if (!SCRIPT_NAME_PATTERN.test(options.scriptName)) {
    abort(`--script-name 取值不合法：${options.scriptName}`, '只允许字母、数字、连字符、下划线与冒号')
  }

  if (!existsSync(path.join(options.cwd, 'package.json'))) {
    abort(`在 ${options.cwd} 找不到 package.json`, '用 --cwd 指定项目目录，或在项目根目录执行')
  }
}

/** 2. 探测 Deno 版本（官方要求 ≥ 2.8） */
function checkDeno() {
  const result = runCapture('deno', ['--version'])

  if (!result.ok) {
    abort(
      '未检测到 deno（部署 CLI 的运行环境）',
      '安装 Deno ≥ 2.8：https://deno.com/ ，装好后重新执行本脚本',
    )
  }

  const match = /deno\s+(\d+)\.(\d+)\.(\d+)/.exec(result.stdout)
  if (!match) abort(`无法解析 deno --version 的输出：${result.stdout.trim().split('\n')[0]}`)

  const version = [Number(match[1]), Number(match[2]), Number(match[3])]
  const [minMajor, minMinor] = MIN_DENO
  const tooOld = version[0] < minMajor || (version[0] === minMajor && version[1] < minMinor)

  if (tooOld) {
    abort(
      `Deno 版本过低：${version.join('.')}（要求 ≥ ${MIN_DENO.join('.')}）`,
      '升级 Deno 后重试：https://deno.com/',
    )
  }

  log.ok(`Deno ${version.join('.')}（要求 ≥ ${MIN_DENO.join('.')}）`)
  return version.join('.')
}

/** 找密钥：--key > 环境变量 > 当前目录 .env。返回来源描述，绝不返回明文供打印 */
function resolveKey(options) {
  if (options.key) return { value: options.key, source: '命令行 --key' }

  const fromEnv = process.env[KEY_NAME]
  if (fromEnv && fromEnv.trim()) return { value: fromEnv.trim(), source: `环境变量 ${KEY_NAME}` }

  const envPath = path.join(options.cwd, '.env')
  if (existsSync(envPath)) {
    const value = readEnvValue(readFileSync(envPath, 'utf8'), KEY_NAME)
    if (value) return { value, source: `${path.relative(process.cwd(), envPath) || '.env'}` }
  }

  return { value: '', source: '' }
}

/** 3. 忽略规则守卫：确认 .env 不会被提交，否则拒绝写入密钥 */
function assertEnvIgnored(options) {
  const envRel = '.env'

  // 权威判定：交给 git（能覆盖父级 .gitignore 与全局 excludes）
  const gitCheck = runCapture('git', ['check-ignore', '-v', envRel], options.cwd)
  if (gitCheck.ok && gitCheck.stdout.trim()) {
    log.ok(`${envRel} 已被忽略（${gitCheck.stdout.trim().split('\n')[0]}）`)
    return
  }

  // 兜底：直接看当前目录的 .gitignore 里有没有 .env 规则
  const gitignorePath = path.join(options.cwd, '.gitignore')
  if (existsSync(gitignorePath)) {
    const lines = readFileSync(gitignorePath, 'utf8').split(/\r?\n/)
    const hasRule = lines.some((raw) => {
      const line = raw.trim()
      if (!line || line.startsWith('#') || line.startsWith('!')) return false
      const normalized = line.replace(/^\//, '').replace(/\/$/, '')
      return normalized === '.env' || normalized === '*' || normalized.endsWith('/.env')
    })
    if (hasRule) {
      log.ok(`${envRel} 已在 .gitignore 中声明忽略`)
      return
    }
  }

  abort(
    `${envRel} 未被 git 忽略，已拒绝写入密钥（安全优先）`,
    `请先在 .gitignore 加入下面一行，再重新执行：\n    .env`,
  )
}

/** 4. 在线校验：密钥有效 + 站点存在（可 --skip-verify 跳过） */
function verifySiteAndKey(options, hasKey) {
  if (options.skipVerify) {
    log.warn('已跳过在线校验（--skip-verify）')
    return
  }
  if (!hasKey) {
    log.warn('未找到密钥，无法在线校验站点（可继续，但要先准备 .env 才能部署）')
    return
  }

  log.info(`运行 ${CLI_CMD} site list 校验密钥与站点（会下载并执行官方远程脚本）…`)
  const result = runCapture('deno', ['-Ar', CLI_URL, 'site', 'list'], options.cwd)

  if (!result.ok) {
    abort(
      '列出站点失败：可能是密钥无效 / 网络无法访问 host.retiehe.com / 密钥没有权限',
      '确认网络可达后重试；离线环境可加 --skip-verify',
    )
  }

  const sites = stripAnsi(result.stdout)
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith('Download') && !line.includes(' '))

  if (sites.includes(options.site)) {
    log.ok(`站点存在：${options.site}`)
    return
  }

  abort(
    `账号下没有找到站点「${options.site}」`,
    `先用向导创建站点，或核对取值（免费域名填子域名部分）。当前账号站点：${sites.join(', ') || '(空)'}`,
  )
}

/** 5. 计算 .env 的目标内容（保留其它变量，只增改目标键） */
function planEnvFile(options, key) {
  const envPath = path.join(options.cwd, '.env')
  const existed = existsSync(envPath)
  const original = existed ? readFileSync(envPath, 'utf8') : ''

  const next = upsertEnvValue(original, KEY_NAME, key)
  return { path: envPath, existed, original, next, changed: original !== next }
}

/** 6. 计算 .env.example 的目标内容（只保证有占位行） */
function planExampleFile(options) {
  const examplePath = path.join(options.cwd, '.env.example')
  const existed = existsSync(examplePath)
  const original = existed ? readFileSync(examplePath, 'utf8') : ''

  if (!existed) {
    const header = [
      '# 热铁盒网页托管（Retinbox）自动部署密钥模板。',
      '# 复制为 .env 并填入自己的密钥；.env 不应提交到 Git（本文件可入库）。',
      '',
    ].join('\n')
    return { path: examplePath, existed, next: `${header}${KEY_NAME}=\n`, changed: true }
  }

  if (readEnvValue(original, KEY_NAME) !== null) {
    return { path: examplePath, existed, next: original, changed: false }
  }

  const eol = detectEol(original)
  const separator = original.endsWith('\n') || original === '' ? '' : eol
  return { path: examplePath, existed, next: `${original}${separator}${KEY_NAME}=${eol}`, changed: true }
}

/** 7. 计算 package.json 的目标内容（只增改一个脚本键，保持 2 空格缩进与末尾换行） */
function planPackageScript(options) {
  const packagePath = path.join(options.cwd, 'package.json')
  const original = readFileSync(packagePath, 'utf8')
  const parsed = JSON.parse(original)

  const command = buildDeployCommand(options)
  const scripts = parsed.scripts && typeof parsed.scripts === 'object' ? parsed.scripts : {}
  const current = scripts[options.scriptName]

  if (current === command) {
    return { path: packagePath, next: original, changed: false, command, conflict: false }
  }
  if (typeof current === 'string' && current !== command && !options.force) {
    return { path: packagePath, next: original, changed: false, command, conflict: true, current }
  }

  parsed.scripts = { ...scripts, [options.scriptName]: command }
  const next = `${JSON.stringify(parsed, null, 2)}\n`
  return { path: packagePath, next, changed: next !== original, command, conflict: false }
}

/** 拼接部署命令（官方参数口径，见 references/official-docs.md 第四节） */
function buildDeployCommand(options) {
  const parts = [`${CLI_CMD} deploy`, `--site ${options.site}`]
  if (options.build) parts.push(`--build ${options.build}`)
  parts.push(`--outdir ${options.outdir}`)
  return parts.join(' ')
}

/* ------------------------------------------------------------------ *
 * 文本与进程工具
 * ------------------------------------------------------------------ */

/** 从 .env 形式的文本里取值；不存在返回 undefined，存在但为空返回 '' */
function readEnvValue(content, name) {
  for (const raw of content.split(/\r?\n/)) {
    const line = raw.trim()
    if (!line || line.startsWith('#')) continue
    const match = /^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$/.exec(line)
    if (!match || match[1] !== name) continue
    return stripQuotes(match[2].trim())
  }
  return undefined
}

/** 增改一个键：保留其它行、顺序与换行风格，末尾保证换行 */
function upsertEnvValue(content, name, value) {
  const eol = detectEol(content)
  const lines = content === '' ? [] : content.split(/\r?\n/)
  const trailingEmpty = lines.length > 0 && lines[lines.length - 1] === ''
  const body = trailingEmpty ? lines.slice(0, -1) : lines

  const target = new RegExp(`^(?:export\\s+)?${name}\\s*=`)
  let replaced = false
  const next = body.map((line) => {
    if (replaced || !target.test(line.trim())) return line
    replaced = true
    return `${name}=${value}`
  })

  if (!replaced) next.push(`${name}=${value}`)
  return `${next.join(eol)}${eol}`
}

/**
 * 沿用文件原有的换行风格。
 *
 * 为什么必须做：Windows 仓库里 `.env` 常是 CRLF，若统一按 `\n` 重建，
 * 内容其实没变也会被判成「有改动」——幂等性直接失效，还会把整文件的行尾改掉。
 */
function detectEol(content) {
  return content.includes('\r\n') ? '\r\n' : '\n'
}

/** 去掉 ANSI 转义（deno 会把进度输出带上颜色，直接解析行会带上控制字符） */
function stripAnsi(text) {
  // eslint-disable-next-line no-control-regex
  return text.replace(/\u001B\[[0-9;]*m/g, '')
}

function stripQuotes(value) {
  if (value.length >= 2 && ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'")))) {
    return value.slice(1, -1)
  }
  return value
}

/**
 * 运行命令并捕获输出；失败不抛异常，交给调用方判定。
 *
 * 默认不用 `shell`（Node 24 对 `shell: true` + 参数数组会告警 DEP0190）。
 * 只有当可执行文件解析不到时（Windows 上某些安装器给的是 `.cmd` 垫片），
 * 才退回 `cmd.exe /c` 执行一次；入参已在 `validateOptions` 里做过字符白名单校验。
 */
function runCapture(command, args, cwd = process.cwd()) {
  const execOptions = { cwd, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 }
  let result = spawnSync(command, args, execOptions)

  if (result.error && result.error.code === 'ENOENT' && process.platform === 'win32') {
    result = spawnSync('cmd.exe', ['/d', '/s', '/c', command, ...args], execOptions)
  }

  return {
    ok: result.status === 0,
    status: result.status,
    stdout: result.stdout ?? '',
    stderr: result.stderr ?? '',
  }
}

/* ------------------------------------------------------------------ *
 * 主流程
 * ------------------------------------------------------------------ */

function main() {
  const options = parseArgs(process.argv.slice(2))
  if (options.help) {
    console.log(HELP.trim())
    return
  }

  console.log('热铁盒网页托管自动部署 · 接入脚本')
  console.log(`项目目录：${options.cwd}${options.dryRun ? '（dry-run：只检查不写文件）' : ''}`)

  log.step('1/6 校验参数')
  validateOptions(options)
  log.ok(`站点 --site ${options.site}`)
  log.ok(`产物 --outdir ${options.outdir}（相对当前目录）`)
  log.ok(options.build ? `构建 --build ${options.build}` : '未指定构建脚本（纯静态站点）')

  log.step('2/6 探测运行环境')
  const denoVersion = checkDeno()

  log.step('3/6 解析密钥（不回显）')
  const key = resolveKey(options)
  if (key.value) {
    log.ok(`已获取 ${KEY_NAME}（来源：${key.source}，长度 ${key.value.length}）`)
  } else if (options.dryRun) {
    log.warn(`未找到 ${KEY_NAME}：dry-run 可继续，但真正接入前需要准备（--key / 环境变量 / .env）`)
  } else {
    abort(
      `未找到 ${KEY_NAME}`,
      '三种来源任选：--key <KEY> / 环境变量 RTH_API_KEY / 当前目录 .env 里的 RTH_API_KEY',
    )
  }

  log.step('4/6 忽略规则守卫')
  assertEnvIgnored(options)

  log.step('5/6 校验站点（在线）')
  verifySiteAndKey(options, Boolean(key.value))

  log.step('6/6 生成计划')
  const envPlan = key.value ? planEnvFile(options, key.value) : null
  const examplePlan = planExampleFile(options)
  const packagePlan = planPackageScript(options)

  if (packagePlan.conflict) {
    log.fail(`package.json 已存在脚本「${options.scriptName}」，且内容不同：`)
    log.info(`  现有：${packagePlan.current}`)
    log.info(`  目标：${packagePlan.command}`)
    abort('已保留现有脚本未做改动', '确认要覆盖时加 --force 重新执行')
  }

  const writes = []

  if (envPlan) {
    if (envPlan.changed) {
      writes.push(`.env            ${envPlan.existed ? '更新' : '新建'} ${KEY_NAME} 行（值不回显，长度 ${key.value.length}）`)
    } else {
      log.ok(`.env 已是最新（${KEY_NAME} 已存在且一致）`)
    }
  }

  if (examplePlan.changed) {
    writes.push(`.env.example    ${examplePlan.existed ? '补充' : '新建'} ${KEY_NAME} 占位行`)
  } else {
    log.ok('.env.example 已是最新')
  }

  if (packagePlan.changed) {
    writes.push(`package.json    写入脚本「${options.scriptName}」`)
  } else {
    log.ok(`package.json 已是最新（脚本「${options.scriptName}」内容一致）`)
  }

  if (writes.length === 0) {
    log.ok('无需改动：配置已经是目标状态（幂等）')
  } else {
    console.log('\n计划写入：')
    for (const line of writes) log.info(line)
  }

  if (options.dryRun) {
    console.log('\n（dry-run）未写入任何文件。确认无误后去掉 --dry-run 重新执行。')
    return
  }

  if (envPlan && envPlan.changed) writeFileSync(envPlan.path, envPlan.next, 'utf8')
  if (examplePlan.changed) writeFileSync(examplePlan.path, examplePlan.next, 'utf8')
  if (packagePlan.changed) writeFileSync(packagePlan.path, packagePlan.next, 'utf8')

  const verifyScript = path.join(path.dirname(fileURLToPath(import.meta.url)), 'verify-deploy.mjs')
  const siteHost = options.site.includes('.') ? options.site : `${options.site}.rth1.xyz`

  console.log('\n完成。下一步：')
  log.info('1) 部署：pnpm run deploy    ← 注意要写 run；直接 pnpm deploy 会命中 pnpm 内建同名命令')
  log.info(`2) 校验：node "${verifyScript}" --url https://${siteHost}/ --dist ${options.outdir}`)
  log.info(`3) 推送即部署（可选）：在代码托管平台配置变量 ${KEY_NAME}，流水线模板见本技能的 assets/`)
  log.info(`环境：Deno ${denoVersion} · 密钥来源 ${key.source}`)
}

main()
