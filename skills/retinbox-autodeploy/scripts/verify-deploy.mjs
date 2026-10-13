#!/usr/bin/env node
/**
 * 热铁盒网页托管（Retinbox）部署上线校验 —— 零依赖 HTTP 比对。
 *
 * 校验「线上跑的就是本地这份产物」：
 *   1. 线上首页引用的 JS/CSS 清单 vs 本地 dist/index.html 的引用清单（集合比对）
 *   2. 逐个资源的 HTTP 状态码与字节数
 *   3. 入口 chunk 的体积差异（托管方会注入保护脚本）→ 默认只告警
 *   4. 可选：单页应用深链是否返回应用外壳
 *
 * 零依赖（Node 18+ 的 global fetch），可放进 CI；**不做浏览器渲染验证** ——
 * 那属于 webapp-testing 技能（需要真浏览器，另有 headless/HTTP2 两个坑）。
 *
 * 用法：
 *   node verify-deploy.mjs --url https://<site>/ --dist <产物目录> [选项]
 *   node verify-deploy.mjs --help
 */

import { existsSync, readFileSync, statSync } from 'node:fs'
import path from 'node:path'
import process from 'node:process'

/* ------------------------------------------------------------------ *
 * 常量
 * ------------------------------------------------------------------ */

/**
 * 默认请求头：托管方会把「不是浏览器发起的请求」直接 403（Server: retinbox），
 * 因此命令行校验必须伪装浏览器。裸 curl / fetch 默认 UA 都会被打回。
 */
const BROWSER_UA =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36'

const DEFAULT_TIMEOUT = 20_000
/** 首页引用里关心的资源类型（其余类型不做体积比对） */
const TRACKED_EXT = /\.(?:js|css)$/i

const HELP = `
热铁盒网页托管部署上线校验（零依赖）

用法：
  node verify-deploy.mjs --url https://<site>/ --dist <产物目录> [选项]

必填：
  --url <url>          站点根地址（缺协议时自动补 https://）
  --dist <dir>         本地构建产物目录（需含 index.html）

可选：
  --deep-link <path>   额外校验单页应用深链，例如 /settings（断言返回应用外壳而非 404）
  --strict-size        要求所有资源字节数完全一致（不看「尾部一致」豁免）
  --timeout <ms>       单请求超时，默认 ${DEFAULT_TIMEOUT}
  --ua <ua>            覆盖默认的浏览器 User-Agent
  --no-assets          只校验首页，不逐个比对资源
  --no-entry-warn      静音「托管方注入了保护脚本」的说明行
  --entry <file>       仅用于打印信息（判定不再依赖它）
  -h, --help           显示本帮助

判定标准：
  · 首页引用的资源清单不一致（按文件名比对，缺失 / 多余）  → 失败
  · 资源状态码非 200                                        → 失败
  · 线上字节数 = 本地                                       → 通过
  · 线上字节数 > 本地 且是 JS 且**尾部逐字一致**            → 通过（托管方前置注入保护脚本，属预期）
  · 线上字节数 > 本地 但尾部不一致，或线上比本地小          → 失败（加 --strict-size 可要求全部精确一致）
  · 深链未返回应用外壳                                      → 失败

典型调用：
  node verify-deploy.mjs --url https://my-site.rth1.xyz/ --dist dist
  node verify-deploy.mjs --url https://my-site.rth1.xyz/ --dist apps/web/dist --deep-link /settings
`

/* ------------------------------------------------------------------ *
 * 输出
 * ------------------------------------------------------------------ */

const results = []

function record(name, ok, detail = '') {
  results.push({ name, ok })
  const mark = ok ? 'PASS' : 'FAIL'
  console.log(`${mark} ${name}${detail ? `   [${detail}]` : ''}`)
}

function warn(message) {
  console.log(`WARN ${message}`)
}

function info(message) {
  console.log(`     ${message}`)
}

function abort(message, hint) {
  console.error(`✗ ${message}`)
  if (hint) console.error(`  提示：${hint}`)
  process.exit(1)
}

/* ------------------------------------------------------------------ *
 * 参数
 * ------------------------------------------------------------------ */

function parseArgs(argv) {
  const options = {
    url: '',
    dist: '',
    deepLink: '',
    entry: '',
    timeout: DEFAULT_TIMEOUT,
    ua: BROWSER_UA,
    noAssets: false,
    noEntryWarn: false,
    strictSize: false,
    help: false,
  }

  const takesValue = new Set(['--url', '--dist', '--deep-link', '--entry', '--timeout', '--ua'])

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i]

    if (arg === '-h' || arg === '--help') {
      options.help = true
      continue
    }
    if (arg === '--no-assets') {
      options.noAssets = true
      continue
    }
    if (arg === '--no-entry-warn') {
      options.noEntryWarn = true
      continue
    }
    if (arg === '--strict-size') {
      options.strictSize = true
      continue
    }
    if (!takesValue.has(arg)) abort(`未知参数：${arg}`, '运行 --help 查看可用参数')

    const value = argv[i + 1]
    if (value === undefined || value.startsWith('--')) abort(`参数 ${arg} 缺少取值`, '运行 --help 查看用法')
    i += 1

    switch (arg) {
      case '--url':
        options.url = value.trim()
        break
      case '--dist':
        options.dist = path.resolve(value.trim())
        break
      case '--deep-link':
        options.deepLink = value.trim()
        break
      case '--entry':
        options.entry = normalizeRef(value.trim())
        break
      case '--timeout':
        options.timeout = Number(value)
        break
      case '--ua':
        options.ua = value.trim()
        break
      default:
        break
    }
  }

  return options
}

function validateOptions(options) {
  if (!options.url) abort('缺少必填参数 --url', '例如 --url https://my-site.rth1.xyz/')
  if (!/^https?:\/\//i.test(options.url)) options.url = `https://${options.url}`
  try {
    options.origin = new URL(options.url).origin
  } catch {
    abort(`--url 不是合法地址：${options.url}`)
  }

  if (!options.dist) abort('缺少必填参数 --dist', '指向构建产物目录，例如 dist 或 apps/web/dist')

  const indexPath = path.join(options.dist, 'index.html')
  if (!existsSync(indexPath)) abort(`在 ${options.dist} 找不到 index.html`, '确认 --dist 指向的是构建产物目录')

  if (!Number.isFinite(options.timeout) || options.timeout <= 0) abort('--timeout 必须是正数（毫秒）')

  return indexPath
}

/* ------------------------------------------------------------------ *
 * HTML 引用抽取
 * ------------------------------------------------------------------ */

/**
 * 统一成可比较的形式。
 *
 * 托管方会**改写部分资源的路径**（实测把受保护的文件改成
 * `/cached-<hash>/<site>/assets/xxx.js`），因此统一以 `/assets/` 为锚点截取，
 * 让「线上 vs 本地」比较的是同一份产物的同一文件名，而不是被平台改写过的前缀。
 */
function normalizeRef(ref) {
  let pathname = ref.trim().replace(/^\.\//, '').split('?')[0].split('#')[0]

  if (/^https?:\/\//i.test(pathname)) {
    try {
      pathname = new URL(pathname).pathname
    } catch {
      /* 保留原值 */
    }
  }

  const anchor = pathname.indexOf('/assets/')
  if (anchor >= 0) return pathname.slice(anchor)

  return pathname.startsWith('/') ? pathname : `/${pathname}`
}

/** 取文件名（用于对「路径被平台改写」的情况做集合比对） */
function basenameOf(ref) {
  return ref.slice(ref.lastIndexOf('/') + 1)
}

/** 去空白后取尾部片段：托管方是**前置**注入，因此尾部应当完全一致 */
function tailSignature(content, length = 300) {
  return content.replace(/\s+/g, ' ').trim().slice(-length)
}

/** 抽取 html 中引用的 js/css（含 <script src>、<link href> 与 modulepreload） */
function extractRefs(html) {
  const refs = new Set()
  const attributePattern = /(?:src|href)\s*=\s*["']([^"']+)["']/gi

  let match = attributePattern.exec(html)
  while (match) {
    const ref = match[1]
    if (TRACKED_EXT.test(ref.split('?')[0])) refs.add(normalizeRef(ref))
    match = attributePattern.exec(html)
  }

  return refs
}

/**
 * 推断入口资源：`<script type="module" src="…">`。
 *
 * 入口 chunk 会被托管方前置注入一段保护脚本（体积必然变大，属预期），
 * 因此它必须与非入口资源区别对待 —— 否则每次校验都会误报失败。
 */
function detectEntry(html) {
  const moduleScript = /<script[^>]*type=["']module["'][^>]*src=["']([^"']+)["'][^>]*>/i.exec(html)
  if (moduleScript) return normalizeRef(moduleScript[1])

  const anyScript = /<script[^>]*src=["']([^"']+\.js)["'][^>]*>/i.exec(html)
  return anyScript ? normalizeRef(anyScript[1]) : ''
}

/* ------------------------------------------------------------------ *
 * HTTP
 * ------------------------------------------------------------------ */

async function request(url, options, method = 'GET') {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), options.timeout)

  try {
    const response = await fetch(url, {
      method,
      redirect: 'follow',
      signal: controller.signal,
      headers: {
        'User-Agent': options.ua,
        Accept: method === 'GET' ? 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8' : '*/*',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Cache-Control': 'no-cache',
      },
    })

    const text = method === 'GET' ? await response.text() : ''
    return { response, text }
  } catch (error) {
    return { error }
  } finally {
    clearTimeout(timer)
  }
}

/** 带错误解释的请求：把网络错误、超时、403 拦截页翻译成可操作的提示 */
async function requestOrExplain(url, options, method = 'GET') {
  const result = await request(url, options, method)

  if (result.error) {
    const reason = result.error.name === 'AbortError' ? `请求超时（>${options.timeout}ms）` : String(result.error.message ?? result.error)
    abort(`请求失败：${url}`, `${reason}；确认网络可达（托管方域名与站点域名都要能访问）`)
  }

  const { response, text } = result

  if (response.status === 403) {
    abort(
      `被托管方拦截：${url} 返回 403`,
      '这是反自动化拦截（Server: retinbox），不是站点故障。已默认带浏览器 UA —— ' +
        '若仍 403，说明出口 IP 被拦（VPN / 代理 / 云服务器），需换网络；详见 references/troubleshooting.md 第 1 条',
    )
  }

  return { response, text }
}

/* ------------------------------------------------------------------ *
 * 校验流程
 * ------------------------------------------------------------------ */

async function main() {
  const options = parseArgs(process.argv.slice(2))
  if (options.help) {
    console.log(HELP.trim())
    return
  }

  const indexPath = validateOptions(options)
  const localHtml = readFileSync(indexPath, 'utf8')
  const localRefs = extractRefs(localHtml)
  const entryRef = options.entry || detectEntry(localHtml)

  console.log('热铁盒网页托管 · 部署上线校验')
  info(`站点：${options.origin}`)
  info(`本地：${options.dist}（引用 ${localRefs.size} 个 js/css）`)
  info(`入口：${entryRef || '(未识别)'}`)
  console.log('')

  // 1) 首页
  const cacheBuster = `?v=${Date.now()}`
  const indexUrl = `${options.origin}/${cacheBuster}`
  const { response: indexResponse, text: liveHtml } = await requestOrExplain(indexUrl, options)

  record('首页可访问（HTTP 200）', indexResponse.status === 200, `status=${indexResponse.status}`)
  record('首页返回应用外壳（而非拦截页）', !liveHtml.includes('Request Blocked'))

  const liveRefs = extractRefs(liveHtml)

  // 2) 引用清单集合比对（按文件名，容忍平台改写路径）
  const localNames = new Set([...localRefs].map(basenameOf))
  const liveNames = new Set([...liveRefs].map(basenameOf))
  const missing = [...localNames].filter((name) => !liveNames.has(name))
  const extra = [...liveNames].filter((name) => !localNames.has(name))

  record(
    '线上引用清单与本地一致',
    missing.length === 0 && extra.length === 0,
    missing.length || extra.length ? `缺少 ${missing.length} / 多余 ${extra.length}` : `${localNames.size} 个`,
  )
  if (missing.length) info(`线上缺少：${missing.join('、')}（说明线上不是这份产物）`)
  if (extra.length) info(`线上多余（可能是未清理干净的旧版本）：${extra.join('、')}`)

  const rewritten = [...liveRefs].filter((ref) => !localRefs.has(ref))
  if (rewritten.length) {
    info(`托管方改写了 ${rewritten.length} 个资源的路径（例如 ${rewritten[0]}）—— 不影响判定，按文件名比对`)
  }

  // 3) 逐资源比对
  if (!options.noAssets) {
    let injectedCount = 0

    for (const ref of [...localRefs].sort()) {
      const localPath = path.join(options.dist, ref.replace(/^\//, ''))
      if (!existsSync(localPath)) {
        record(`资源存在（本地）：${ref}`, false, '本地产物里找不到该文件')
        continue
      }

      const localSize = statSync(localPath).size
      const isScript = /\.m?js$/i.test(ref)

      // HEAD 优先（省流量）；不支持时退回 GET 取 content-length
      const head = await request(`${options.origin}${ref}`, options, 'HEAD')
      let status = head.error ? 0 : head.response.status
      let remoteSize = head.error ? NaN : Number(head.response.headers.get('content-length') ?? NaN)

      if (head.error || status === 405 || status === 501 || Number.isNaN(remoteSize)) {
        const get = await request(`${options.origin}${ref}`, options, 'GET')
        if (get.error) {
          record(`资源可访问：${ref}`, false, String(get.error.message ?? get.error))
          continue
        }
        status = get.response.status
        remoteSize = Number(get.response.headers.get('content-length') ?? NaN)
        if (Number.isNaN(remoteSize)) remoteSize = Buffer.byteLength(get.text, 'utf8')
      }

      if (status !== 200) {
        record(`资源可访问：${ref}`, false, `status=${status}`)
        continue
      }

      if (remoteSize === localSize) {
        record(`资源字节一致：${ref}`, true, `${localSize} B`)
        continue
      }

      // 线上更小：注入只会让文件变大，变小必然是别的东西 → 直接失败
      if (remoteSize < localSize) {
        record(`资源字节一致：${ref}`, false, `本地 ${localSize} B / 线上 ${remoteSize} B（线上更小，不是注入导致的）`)
        continue
      }

      /**
       * 线上更大：托管方会对部分 JS **前置注入**保护脚本（实测不止入口 chunk，
       * `utils` / `vault` 这类被首页引用的大 chunk 同样会被注入）。
       * 判定依据因此改为「尾部是否一致」——注入只加在开头，尾部应当逐字相同。
       */
      if (!options.strictSize && isScript) {
        const get = await request(`${options.origin}${ref}`, options, 'GET')
        if (!get.error) {
          const localContent = readFileSync(localPath, 'utf8')
          const sameTail = tailSignature(get.text) === tailSignature(localContent)
          injectedCount += 1

          if (sameTail) {
            if (!options.noEntryWarn) {
              info(`托管方注入保护脚本：${ref}  本地 ${localSize} B / 线上 ${remoteSize} B（+${remoteSize - localSize} B，尾部一致）`)
            }
            record(`资源内容等价（尾部一致）：${ref}`, true, `${localSize} B → ${remoteSize} B`)
            continue
          }
        }
      }

      record(`资源字节一致：${ref}`, false, `本地 ${localSize} B / 线上 ${remoteSize} B`)
    }

    if (injectedCount > 0 && !options.noEntryWarn) {
      info(`共 ${injectedCount} 个 JS 被平台注入（尾部一致即视为同一份产物）；详见 references/troubleshooting.md 第 2 条`)
    }
  } else {
    info('（--no-assets：跳过逐资源比对）')
  }

  // 4) 深链（可选）
  if (options.deepLink) {
    const deepUrl = `${options.origin}${options.deepLink.startsWith('/') ? '' : '/'}${options.deepLink}`
    const { response: deepResponse, text: deepHtml } = await requestOrExplain(deepUrl, options)

    const isShell = deepResponse.status === 200 && deepHtml.includes('id="app"') && extractRefs(deepHtml).size > 0
    record(`深链可直达应用：${options.deepLink}`, isShell, `status=${deepResponse.status}`)
    if (!isShell && deepResponse.status === 200) {
      info('返回了内容但不是应用外壳 → 托管侧可能未配置「回退到 index.html」；')
      info('不要为此把应用改成 hash 路由（属产品行为变更），应在托管控制台配置回退')
    }
  }

  // 汇总
  const failed = results.filter((item) => !item.ok)
  console.log('')
  console.log(`合计 ${results.length} 项，通过 ${results.length - failed.length} 项，失败 ${failed.length} 项`)
  if (failed.length) {
    console.log(`失败项：${failed.map((item) => item.name).join(' / ')}`)
    process.exit(1)
  }
}

main()
