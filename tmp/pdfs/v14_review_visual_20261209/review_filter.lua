function Code(el)
  if FORMAT:match('latex') then return pandoc.RawInline('latex', '\\path{' .. el.text .. '}') end
end
function Header(el)
  if FORMAT:match('latex') then
    return {pandoc.RawBlock('latex', '\\needspace{5\\baselineskip}'), el}
  end
end
