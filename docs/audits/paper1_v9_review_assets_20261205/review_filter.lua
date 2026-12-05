function Code(el)
  if FORMAT:match('latex') then
    return pandoc.RawInline('latex', '\\path{' .. el.text .. '}')
  end
end

function Header(el)
  if FORMAT:match('latex') then
    local t = pandoc.utils.stringify(el.content)
    if el.level == 2 and t:match('^一、') then
      return {pandoc.RawBlock('latex', '\\clearpage\\tableofcontents\\clearpage'), el}
    elseif el.level == 2 and t:match('^附录 [A-F]') then
      return {pandoc.RawBlock('latex', '\\clearpage'), el}
    elseif el.level >= 2 then
      return {pandoc.RawBlock('latex', '\\needspace{4\\baselineskip}'), el}
    end
  end
end
