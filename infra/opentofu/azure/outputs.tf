output "resource_group_name" {
  value       = azurerm_resource_group.vitryc.name
  description = "Azure Resource Group containing the Vitryc Enterprise stack."
}

output "studio_fqdn" {
  value       = azurerm_container_app.vitryc_studio.ingress[0].fqdn
  description = "Azure Container App ingress FQDN for Vitryc Studio."
}

output "postgres_fqdn" {
  value       = azurerm_postgresql_flexible_server.vitryc.fqdn
  description = "Private Azure PostgreSQL 17 Flexible Server FQDN."
}
