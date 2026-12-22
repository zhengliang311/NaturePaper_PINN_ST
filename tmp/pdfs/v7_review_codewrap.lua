function Code(el)
  if FORMAT:match('latex') then
    return pandoc.RawInline('latex', '\\path{' .. el.text .. '}')
  end
end

function Header(el)
  if FORMAT:match('latex') and el.level == 2 then
    local t = pandoc.utils.stringify(el.content)
    if t:match('^一、') then
      return {pandoc.RawBlock('latex', '\\clearpage\\tableofcontents\\clearpage'), el}
    elseif t:match('^附录 [A-F]') then
      return {pandoc.RawBlock('latex', '\\clearpage'), el}
    end
  end
end
