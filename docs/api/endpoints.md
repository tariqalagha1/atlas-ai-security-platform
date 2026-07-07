# AISP Platform — API Reference

## Base URL
`http://localhost:4000/api/v1`

## Authentication
Bearer token (JWT) in `Authorization` header:
```
Authorization: Bearer <jwt_token>
```

## Tenant Context
All requests scoped to tenant via JWT claim or `X-Tenant-ID` header.

## Endpoints

### Tenants
| Method | Path | Description |
|--------|------|-------------|
| GET | `/tenants` | List tenants (superadmin) |
| GET | `/tenants/:id` | Get tenant details |
| PATCH | `/tenants/:id` | Update tenant config |
| POST | `/tenants/:id/members` | Add member |
| DELETE | `/tenants/:id/members/:userId` | Remove member |

### Targets
| Method | Path | Description |
|--------|------|-------------|
| GET | `/targets` | List targets |
| POST | `/targets` | Create target |
| GET | `/targets/:id` | Get target details |
| PATCH | `/targets/:id` | Update target |
| DELETE | `/targets/:id` | Soft-delete target |

### Assessments
| Method | Path | Description |
|--------|------|-------------|
| GET | `/assessments` | List assessments |
| POST | `/assessments` | Create assessment |
| GET | `/assessments/:id` | Get assessment (with findings) |
| PATCH | `/assessments/:id` | Update status |
| POST | `/assessments/:id/run` | Trigger assessment run |

### Findings
| Method | Path | Description |
|--------|------|-------------|
| GET | `/findings` | List findings (with filters) |
| GET | `/findings/:id` | Get finding (with evidence) |
| PATCH | `/findings/:id` | Update status/severity |
| POST | `/findings/:id/evidence` | Attach evidence |

### Webhooks
| Method | Path | Description |
|--------|------|-------------|
| GET | `/webhooks` | List webhooks |
| POST | `/webhooks` | Create webhook |
| DELETE | `/webhooks/:id` | Delete webhook |
| GET | `/webhooks/:id/deliveries` | View delivery history |

### Schedules
| Method | Path | Description |
|--------|------|-------------|
| GET | `/schedules` | List schedules |
| POST | `/schedules` | Create schedule |
| PATCH | `/schedules/:id` | Update schedule |
| DELETE | `/schedules/:id` | Delete schedule |
