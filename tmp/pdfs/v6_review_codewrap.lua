function Code(el)
  if FORMAT:match('latex') then
    return pandoc.RawInline('latex', '\\path{' .. el.text .. '}')
  end
end

function Header(el)
  if FORMAT:match('latex') and el.level == 2 and pandoc.utils.stringify(el.content):match('^一、') then
    return {pandoc.RawBlock('latex', '\\clearpage\\tableofcontents\\clearpage'), el}
  end
end
