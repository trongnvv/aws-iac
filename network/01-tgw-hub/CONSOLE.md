# Lab 1 — TGW hub + segmentation: console walkthrough

Same lab as the Terraform in this folder, done by hand — useful for exam-style click-through
practice, or to see exactly what each resource is for before reading the `.tf` files. Region:
`ap-southeast-1` unless noted. Steps 1-12 = **Core** (3 VPCs + TGW hub + segmentation). Steps 13-14
= the two **optional** stretch layers (`5-egress`, `6-region2-peering`) — do Core first, both
stretch sections assume it's already up.

## 1. Three VPCs
**VPC console → Your VPCs → Create VPC** (VPC only, not "VPC and more") — repeat 3×:

| Name | CIDR |
|---|---|
| `net-lab-shared` | `10.0.0.0/16` |
| `net-lab-prod` | `10.1.0.0/16` |
| `net-lab-dev` | `10.2.0.0/16` |

## 2. One subnet per VPC (+ one extra for shared)
**VPC console → Subnets → Create subnet**, one at a time:

| VPC | Name | CIDR | AZ |
|---|---|---|---|
| `net-lab-shared` | `net-lab-shared-public` | `10.0.0.0/24` | pick AZ **a** — use the same AZ for every subnet below |
| `net-lab-prod` | `net-lab-prod-public` | `10.1.0.0/24` | AZ a |
| `net-lab-dev` | `net-lab-dev-public` | `10.2.0.0/24` | AZ a |
| `net-lab-shared` | `net-lab-shared-tgw` | `10.0.255.0/24` | AZ a |

The 4th one (`-tgw`) is the **shared VPC's dedicated TGW-attachment subnet** — keeps the shared
VPC's own public subnet free for a future NAT (step 13, `5-egress`) without the TGW attachment
competing for it.

For the three `-public` subnets: **Subnet → Edit subnet settings → enable Auto-assign public IPv4**.

## 3. Internet Gateways
**VPC console → Internet gateways → Create internet gateway**, one per VPC (`net-lab-shared`,
`net-lab-prod`, `net-lab-dev`) → **Actions → Attach to VPC** → pick the matching VPC.

## 4. Route tables (one per VPC, for the `-public` subnet)
**VPC console → Route tables → Create route table**, one per VPC, associate with that VPC's
`-public` subnet (**Route tables → Subnet associations → Edit subnet associations**):

- Add route `0.0.0.0/0 → Internet Gateway` (pick that VPC's IGW) — this is what Session Manager
  needs to reach AWS's SSM endpoints.
- **Leave the `10.0.0.0/8 → TGW` route out for now** — you can't create it until the TGW exists
  (step 7). Come back and add it after step 11.

The `-tgw` subnet (shared VPC) needs its own separate route table too (empty for now, no 0/0 —
it's not going to be a public-facing subnet). Create it, associate it to `net-lab-shared-tgw`.

## 5. Security groups
**VPC console → Security groups → Create security group**, one per VPC, named `net-lab-<name>`:
- Inbound: **ICMP, All**, source `10.0.0.0/8` (ping from any lab VPC)
- Outbound: leave the default **All traffic, 0.0.0.0/0**

## 6. Transit Gateway
**VPC console → Transit Gateways → Create transit gateway**
- Name: `net-lab`
- **Uncheck** "Default route table association" and "Default route table propagation" — this lab
  segments traffic by hand with two custom route tables, not the default one.
- Everything else default. Creation takes a minute or two.

## 7. TGW attachments (3×)
**VPC console → Transit Gateway attachments → Create transit gateway attachment**, once per VPC:

| Name | VPC | Subnet |
|---|---|---|
| `net-lab-shared` | `net-lab-shared` | `net-lab-shared-tgw` |
| `net-lab-prod` | `net-lab-prod` | `net-lab-prod-public` |
| `net-lab-dev` | `net-lab-dev` | `net-lab-dev-public` |

Attachment type: **VPC**. Leave DNS support on.

## 8. Two TGW route tables
**VPC console → Transit Gateway route tables → Create transit gateway route table**:
- `net-lab-shared` (the "shared" route table — shared VPC's attachment lives here)
- `net-lab-spoke` (prod + dev attachments live here)

### Associate
**Transit Gateway route tables → [table] → Associations tab → Create association**:
- `net-lab-shared` table ← associate the **shared** attachment
- `net-lab-spoke` table ← associate the **prod** attachment, then again for the **dev** attachment

### Propagate (this is the segmentation)
**Transit Gateway route tables → [table] → Propagations tab → Create propagation**:
- `net-lab-shared` table ← propagate **prod** attachment, then **dev** attachment (shared VPC
  learns routes to both spokes)
- `net-lab-spoke` table ← propagate **shared** attachment (both spokes learn the route to shared)

**Do NOT propagate prod into the spoke table, or dev into the spoke table** — that's the whole
point: the spoke table only ever learns "shared," never its sibling spoke. This is what makes
prod ⊥ dev.

## 9. Back to the VPC route tables — add the TGW route
Now that the TGW exists, go back to each of the 3 `-public` route tables from step 4 (shared,
prod, dev) and add:
- `10.0.0.0/8 → Transit Gateway` (pick `net-lab`)

## 10. SSM access for the test instances (no SSH, no bastion)
**IAM console → Roles → Create role**
- Trusted entity: **AWS service → EC2**
- Permissions: attach **AmazonSSMManagedInstanceCore**
- Name: `net-lab-ssm`

This auto-creates an instance profile of the same name — EC2 picks it up by role name when you
launch.

## 11. Test EC2 in each VPC
**EC2 console → Launch instance**, once per VPC (shared/prod/dev):
- AMI: **Amazon Linux 2023**, architecture **arm64** (matches `t4g.micro`)
- Instance type: `t4g.micro`
- Network: that VPC's `-public` subnet (shared uses `-public`, not `-tgw` — the test host doesn't
  live in the TGW-attachment subnet)
- **Key pair: None** — SSM only, no SSH
- IAM instance profile: `net-lab-ssm`
- Security group: that VPC's security group from step 5
- Name: `net-lab-<vpc>`

## 12. Verify
**EC2 console → select the shared instance → Connect → Session Manager → Connect** (no SSH key
needed). From inside:
```bash
ping <prod private IP>   # OK — shared can reach both spokes
ping <dev private IP>    # OK
```
Now **Connect** to the **prod** instance instead:
```bash
ping <dev private IP>    # times out — prod ⊥ dev, exactly as designed
```

Find private IPs under **EC2 → Instances → [instance] → Private IPv4 address**.

## 13. Optional — centralized egress (layer `5-egress`)
Gives the two spokes a **private subnet** (no IGW) that reaches the internet through **one NAT**
in the shared VPC, via the TGW — instead of each spoke needing its own NAT.

**Private subnets** — **VPC console → Subnets → Create subnet**:

| VPC | Name | CIDR | AZ |
|---|---|---|---|
| `net-lab-prod` | `net-lab-prod-private` | `10.1.100.0/24` | AZ a (same as the public one) |
| `net-lab-dev` | `net-lab-dev-private` | `10.2.100.0/24` | AZ a |

**Route tables for them** — one per private subnet, route `0.0.0.0/0 → Transit Gateway` (`net-lab`),
associate to the matching private subnet. (No IGW route — that's the point, it's private.)

**NAT Gateway** — **VPC console → NAT gateways → Create NAT gateway**:
- Subnet: `net-lab-shared-public` (the shared VPC's **public** subnet, not its `-tgw` one)
- Allocate a new Elastic IP for it

**Return path** — edit `net-lab-shared-tgw`'s route table (created empty back in step 4):
- Add route `0.0.0.0/0 → NAT Gateway` (the one you just made)

**TGW spoke route table — static route, not propagation:**
**Transit Gateway route tables → `net-lab-spoke` → Static routes tab → Create static route**:
- CIDR `0.0.0.0/0` → attachment `net-lab-shared` (the shared VPC's attachment)

This is deliberately a **static** route, not a propagation — the shared attachment doesn't
advertise `0.0.0.0/0` on its own, you're telling the spoke table "send unmatched traffic to shared."

**Private test hosts** — **EC2 console → Launch instance**, once per spoke, same pattern as step
11 but: network = the new `-private` subnet, **no auto-assign public IP** (there's no IGW route
to use one anyway), same SG/instance profile as before.

**Verify** — Session Manager into a private test host:
```bash
curl -s https://checkip.amazonaws.com   # returns the NAT Gateway's Elastic IP, not the host's own
```

## 14. Optional — cross-region TGW peering (layer `6-region2-peering`)
A second region's VPC + TGW, peered to this lab's hub — proves TGW peering is **static-route-only,
never propagated**. You'll switch the console's region selector (top right) back and forth —
noted explicitly below each time.

**🌏 Switch region to Asia Pacific (Tokyo) `ap-northeast-1`.**

1. **VPC** `net-lab-region2`, CIDR `10.99.0.0/16`.
2. **Subnet** `net-lab-region2-public`, `10.99.0.0/24`, AZ a (of `ap-northeast-1`), auto-assign public IPv4 on.
3. **Internet Gateway** → attach to `net-lab-region2`.
4. **Route table**, associate to the subnet: `0.0.0.0/0 → Internet Gateway`. (The `10.0.0.0/8 → TGW`
   route gets added in step 10, once the TGW exists.)
5. **Security group** `net-lab-region2`: inbound ICMP from `10.0.0.0/8`, egress all.
6. **Transit Gateway** `net-lab-region2` — same as step 6 in Core: **uncheck** default route table
   association/propagation.
7. **TGW attachment**: type **VPC**, VPC `net-lab-region2`, subnet `net-lab-region2-public`.
8. **TGW route table** `net-lab-region2` → **Associations → Create association** → the VPC
   attachment from step 7. (Single flat table here — no segmentation needed for one VPC.)

**🌏 Switch region back to `ap-southeast-1` (home).**

9. **VPC console → Transit Gateway attachments → Create transit gateway attachment**:
   - Attachment type: **Peering Connection** (not "VPC")
   - Local Transit Gateway: `net-lab`
   - Peer account: your own account ID (prefilled, same account)
   - Peer region: **Asia Pacific (Tokyo) ap-northeast-1**
   - Peer Transit Gateway ID: the `net-lab-region2` TGW's ID (copy it from the Tokyo region's
     Transit Gateways page before switching back, or paste it if the console offers a picker)

**🌏 Switch region to `ap-northeast-1` again.**

10. **VPC console → Transit Gateway attachments** → find the peering attachment (status
    **Pending Acceptance**) → select it → **Actions → Accept transit gateway peering attachment**.
11. **Transit Gateway route tables → `net-lab-region2` → Associations → Create association** →
    the peering attachment (now accepted).
12. Same route table → **Static routes tab → Create static route**: CIDR `10.0.0.0/16` (home's
    shared VPC) → the peering attachment.
13. Go back to the region2 VPC's own route table (step 4) → add route `10.0.0.0/8 → Transit
    Gateway` (`net-lab-region2`) — now that the TGW exists.
14. **EC2 console → Launch instance**: `net-lab-region2` VPC, the public subnet, `t4g.micro`,
    Amazon Linux 2023 arm64, SG from step 5, **same `net-lab-ssm` IAM instance profile** (IAM is
    global — the role from Core step 10 works in any region), no key pair.

**🌏 Switch region back to `ap-southeast-1` (home).**

15. **Transit Gateway route tables → `net-lab-shared` → Associations → Create association** →
    the peering attachment (shows up here too, from the home side).
16. Same route table → **Static routes tab → Create static route**: CIDR `10.99.0.0/16`
    (region2's VPC) → the peering attachment.

**Verify** — Session Manager into the `shared` host (home) and the region2 test host, ping each
other's private IP across the peering link. If it times out, the single most common miss is step
10 (accepter side never actually accepted) or a missing static route on one side (15/16 or 12) —
peering routes don't propagate, so **both directions need their own explicit route**.

## Clean up
Delete in this order (reverse of creation) or the VPC deletions will fail with dependency errors.
**Region2 side first** (switch to `ap-northeast-1`): EC2 instance → TGW peering attachment (from
either side) → TGW route table → Transit Gateway → IGW (detach) → subnet → VPC. **Then back in
`ap-southeast-1`**: egress test hosts → NAT Gateway (+ release its EIP) → EC2 instances → TGW
attachments (wait for them to detach) → Transit Gateway → TGW route tables → VPC route table
entries referencing the TGW → Internet Gateways (detach first) → subnets → VPCs → the
`net-lab-ssm` IAM role.
