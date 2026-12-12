# Publishes a new version of GB Power Market to Azure from this PC.
#
# Needs: Docker Desktop running, Azure CLI signed in (az login) and Terraform.
# The dashboard is not built here: it deploys to GitHub Pages when you push. Run from anywhere:  .\scripts\publish.ps1
# It stops before changing any infrastructure and asks you to read the plan.

param([string]$Tag = "2")
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$RegistryName = "gbpowerspc6e58670e"
$Registry = "$RegistryName.azurecr.io"
$ResourceGroup = "gb-power-rg"
$Storage = "gbpowerspc6e58670e"
$Site = "https://gbpowerprice.dev"

# PowerShell does not stop on a failed native command by itself.
function Step([string]$What, [scriptblock]$Block) {
    & $Block
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit code $LASTEXITCODE)." }
}

function Wait-Job([string]$Job) {
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Seconds 10
        $status = az containerapp job execution list -n $Job -g $ResourceGroup --query "[0].properties.status" -o tsv
        Write-Host "   $Job : $status"
        if ($status -eq "Succeeded") { return }
        if ($status -eq "Failed") { throw "$Job failed. Check its logs in the Azure portal." }
    }
    throw "$Job did not finish within 10 minutes."
}

Write-Host "1/5 Building and pushing the backend image (tag $Tag)..." -ForegroundColor Cyan
Step "Registry login" { az acr login -n $RegistryName }
Step "Docker build" { docker build -t "$Registry/gbpower-api:$Tag" "$Root\backend" }
Step "Docker push" { docker push "$Registry/gbpower-api:$Tag" }

Write-Host "2/5 Planning infrastructure changes..." -ForegroundColor Cyan
Push-Location "$Root\infra"
try {
    Step "Terraform plan" { terraform plan -out tfplan }
    Write-Host ""
    Write-Host "Read the plan above. Nothing should be destroyed: if it says destroy, type no."
    Write-Host "Changes to the API and jobs (new settings or a new image) are expected."
    $answer = Read-Host "Apply this plan? Type yes to continue"
    if ($answer -ne "yes") { throw "Stopped before applying. Nothing in Azure was changed." }
    Step "Terraform apply" { terraform apply tfplan }
}
finally {
    Remove-Item tfplan -ErrorAction SilentlyContinue
    Pop-Location
}

Write-Host "3/5 Creating the new database tables..." -ForegroundColor Cyan
Step "Start migration" { az containerapp job start -n gbpower-migrate -g $ResourceGroup -o none }
Wait-Job "gbpower-migrate"

# The dashboard itself deploys to GitHub Pages on every push (.github/workflows/pages.yml).
# The old storage website keeps one page that redirects visitors to the new domain.
Write-Host "4/5 Pointing the old site at $Site..." -ForegroundColor Cyan
$key = az storage account keys list -g $ResourceGroup -n $Storage --query "[0].value" -o tsv
Step "Old site redirect" {
    az storage blob upload --account-name $Storage --container-name '$web' --name index.html --file "$Root\scripts\old-site\index.html" --content-type "text/html" --account-key $key --overwrite true -o none
}

Write-Host "5/5 Collecting now, so carbon forecasts appear straight away..." -ForegroundColor Cyan
Step "Start collection" { az containerapp job start -n gbpower-collect -g $ResourceGroup -o none }
Wait-Job "gbpower-collect"

Write-Host ""
Write-Host "Done. Open $Site and sign up for an alert with your own email." -ForegroundColor Green
Write-Host "Check your spam folder: Azure's default sending address often lands there."
