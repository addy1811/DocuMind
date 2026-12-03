const CITE_RE = /\((pp?\.)\s*(\d+(?:\s*(?:,|-|–|and)\s*\d+)*)\)/gi

export function linkCitations(text) {
  return text.replace(CITE_RE, (_, label, nums) => `[${label} ${nums.replace(/\s*-\s*/g, '–')}](#cite)`)
}
export function citedPages(text) {
  const pages = new Set()
  for (const m of text.matchAll(CITE_RE)) {
    const nums = m[2].match(/\d+/g).map(Number)
    const isRange = /^\s*\d+\s*[-–]\s*\d+\s*$/.test(m[2])
    if (isRange && nums[1] >= nums[0] && nums[1] - nums[0] < 50) {
      for (let n = nums[0]; n <= nums[1]; n++) pages.add(n)
    } else {
      nums.forEach((n) => pages.add(n))
    }
  }
  return [...pages].sort((a, b) => a - b)
}
