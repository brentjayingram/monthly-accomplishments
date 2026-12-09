<#
.SYNOPSIS
  Optional, Windows only. Creates a monthly accomplishments page in the
  OneNote desktop app from the skill's content JSON.

.DESCRIPTION
  Uses the OneNote desktop app through COM. OneNote for Windows must be
  installed, and the notebook must be open in it. This does not work with
  OneNote for Mac, OneNote on the web, or Linux.

  The page title is the "title" in the content JSON, for example
  "November 2026". Month pages are kept in date order when their titles
  can be read as dates.

  If a page with the same title exists, the script replaces it only if this
  script wrote it and nobody edited it since. Otherwise it changes nothing.
  The script keeps that record in "<ContentFile>.onenote-stamp".

.EXAMPLE
  .\New-OneNotePage.ps1 -ContentFile ~\Documents\Accomplishments\.data\2026-11.json -Notebook "My Notebook" -Section "Accomplishments"
#>
param(
    [Parameter(Mandatory)] [string]$ContentFile,
    [Parameter(Mandatory)] [string]$Notebook,
    [Parameter(Mandatory)] [string]$Section
)

$ErrorActionPreference = 'Stop'

$content = Get-Content -Raw -Encoding UTF8 $ContentFile | ConvertFrom-Json
$title = [string]$content.title
if (-not $title) { throw "The content file has no title." }

$parts = @(
    @('situation', 'Situation'), @('challenge', 'Challenge'), @('task', 'Task'),
    @('action', 'Action'), @('result', 'Result'), @('points', 'Highlights')
)

function Get-TitleDate([string]$text) {
    foreach ($culture in @([Globalization.CultureInfo]::CurrentCulture, [Globalization.CultureInfo]::InvariantCulture)) {
        $d = [datetime]::MinValue
        if ([datetime]::TryParseExact($text, 'MMMM yyyy', $culture, 'None', [ref]$d)) { return $d }
    }
    return $null
}

function ConvertTo-OneNoteHtml([string]$text) {
    $escaped = [Security.SecurityElement]::Escape($text)
    $escaped = [regex]::Replace($escaped, '`([^`]+)`', '<span style=''font-family:Consolas''>$1</span>')
    return $escaped.Replace(']]>', ']]&gt;')
}

function New-Line([string]$text, [int]$style) {
    '<one:OE quickStyleIndex="{0}"><one:T><![CDATA[{1}]]></one:T></one:OE>' -f $style, (ConvertTo-OneNoteHtml $text)
}

function New-Part([string]$label, $items) {
    $bullets = (@($items) | Where-Object { $_ } | ForEach-Object {
        '<one:OE quickStyleIndex="1"><one:List><one:Bullet bullet="2" /></one:List><one:T><![CDATA[{0}]]></one:T></one:OE>' -f (ConvertTo-OneNoteHtml ([string]$_))
    }) -join ''
    if (-not $bullets) { return '' }
    '<one:OE quickStyleIndex="1"><one:T><![CDATA[<span style=''font-weight:bold''>{0}</span>]]></one:T><one:OEChildren>{1}</one:OEChildren></one:OE>' -f $label, $bullets
}

try {
    $on = New-Object -ComObject OneNote.Application
} catch {
    throw "The OneNote desktop app is not installed, or it cannot be reached through COM."
}

$xml = ''
$on.GetHierarchy('', 4, [ref]$xml)
[xml]$h = $xml
$nsUri = $h.DocumentElement.NamespaceURI
$ns = New-Object Xml.XmlNamespaceManager $h.NameTable
$ns.AddNamespace('one', $nsUri)

$nb = @($h.SelectNodes('//one:Notebook', $ns)) | Where-Object { $_.name -eq $Notebook } | Select-Object -First 1
if (-not $nb) { throw "Notebook '$Notebook' is not open in OneNote." }
$sec = @($nb.SelectNodes('.//one:Section', $ns)) | Where-Object { $_.name -eq $Section } | Select-Object -First 1
if (-not $sec) { throw "Section '$Section' was not found in notebook '$Notebook'." }

# OneNote does not change a page's lastModifiedTime reliably when its text
# changes, so edits are found by comparing a hash of the page text.
function Get-PageTextHash([string]$id) {
    $pageXml = ''
    $on.GetPageContent($id, [ref]$pageXml, 0)
    [xml]$px = $pageXml
    $pxns = New-Object Xml.XmlNamespaceManager $px.NameTable
    $pxns.AddNamespace('one', $nsUri)
    $text = (@($px.SelectNodes('//one:Outline//one:T', $pxns)) | ForEach-Object { $_.InnerText }) -join "`n"
    $sha = [Security.Cryptography.SHA256]::Create()
    return [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($text))).Replace('-', '')
}

$stampFile = "$ContentFile.onenote-stamp"
$existing = @($sec.SelectNodes('one:Page', $ns)) | Where-Object { $_.name -eq $title } | Select-Object -First 1
if ($existing) {
    $unedited = (Test-Path $stampFile) -and ((Get-Content -Raw $stampFile).Trim() -eq (Get-PageTextHash $existing.ID))
    if (-not $unedited) {
        Write-Output "kept: OneNote page '$title' exists and was edited by hand (or was not made by this script). Nothing changed."
        return
    }
    $pageId = $existing.ID
} else {
    $pageId = ''
    $on.CreateNewPage($sec.ID, [ref]$pageId, 0)
    $titleDate = Get-TitleDate $title
    if ($titleDate) {
        $secXml = ''
        $on.GetHierarchy($sec.ID, 4, [ref]$secXml)
        [xml]$s = $secXml
        $sns = New-Object Xml.XmlNamespaceManager $s.NameTable
        $sns.AddNamespace('one', $nsUri)
        $pages = @($s.SelectNodes('/one:Section/one:Page', $sns))
        $newNode = $pages | Where-Object { $_.ID -eq $pageId }
        $before = $pages | Where-Object { $_.ID -ne $pageId -and ($d = Get-TitleDate ([string]$_.name)) -and $d -gt $titleDate } | Select-Object -First 1
        if ($before) {
            [void]$newNode.ParentNode.RemoveChild($newNode)
            [void]$before.ParentNode.InsertBefore($newNode, $before)
            $on.UpdateHierarchy($s.OuterXml)
        }
    }
}

$body = New-Object Text.StringBuilder
if ($content.summary) { [void]$body.Append((New-Line ([string]$content.summary) 1)) }
foreach ($item in @($content.items)) {
    [void]$body.Append((New-Line ([string]$item.name) 2))
    foreach ($p in $parts) {
        $value = $item.($p[0])
        if ($value) { [void]$body.Append((New-Part $p[1] $value)) }
    }
}
if ($content.footer) { [void]$body.Append((New-Line ([string]$content.footer) 1)) }

$pageXml = @"
<?xml version="1.0"?>
<one:Page xmlns:one="$nsUri" ID="$pageId">
  <one:QuickStyleDef index="0" name="PageTitle" fontColor="automatic" highlightColor="automatic" font="Calibri Light" fontSize="20.0" spaceBefore="0.0" spaceAfter="0.0" />
  <one:QuickStyleDef index="1" name="p" fontColor="automatic" highlightColor="automatic" font="Calibri" fontSize="11.0" spaceBefore="0.0" spaceAfter="0.0" />
  <one:QuickStyleDef index="2" name="h2" fontColor="#2E75B5" highlightColor="automatic" font="Calibri" fontSize="14.0" spaceBefore="0.8" spaceAfter="0.3" />
  <one:Title><one:OE quickStyleIndex="0"><one:T><![CDATA[$(ConvertTo-OneNoteHtml $title)]]></one:T></one:OE></one:Title>
  <one:Outline><one:OEChildren>$($body.ToString())</one:OEChildren></one:Outline>
</one:Page>
"@

if ($existing) {
    $oldXml = ''
    $on.GetPageContent($pageId, [ref]$oldXml, 0)
    [xml]$old = $oldXml
    $pns = New-Object Xml.XmlNamespaceManager $old.NameTable
    $pns.AddNamespace('one', $nsUri)
    foreach ($o in $old.SelectNodes('//one:Outline', $pns)) { $on.DeletePageContent($pageId, $o.objectID) }
}
$on.UpdatePageContent($pageXml)

Set-Content -Encoding ascii -Path $stampFile -Value (Get-PageTextHash $pageId)

$status = if ($existing) { 'updated' } else { 'created' }
Write-Output "${status}: OneNote page '$title' in $Notebook > $Section."
