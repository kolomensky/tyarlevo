-- Tyarlevo map builder library (prepended to every chunk)
local Terrain = workspace.Terrain
local ROOT_NAME = "Tyarlevo"
-- The ground is filled with FillBlock up to y=0, but smooth terrain renders that
-- surface half a voxel higher, at y=2. Flat features are placed relative to it.
local GROUND_Y = 2

local function root()
	local r = workspace:FindFirstChild(ROOT_NAME)
	if not r then
		r = Instance.new("Folder")
		r.Name = ROOT_NAME
		r.Parent = workspace
	end
	return r
end

local function sub(name)
	local r = root()
	local f = r:FindFirstChild(name)
	if not f then
		f = Instance.new("Folder")
		f.Name = name
		f.Parent = r
	end
	return f
end

local function part(cls, size, cf, color, mat)
	local p = Instance.new(cls)
	p.Anchored = true
	p.Size = size
	p.CFrame = cf
	p.Color = color
	p.Material = mat or Enum.Material.SmoothPlastic
	p.TopSurface = Enum.SurfaceType.Smooth
	p.BottomSurface = Enum.SurfaceType.Smooth
	return p
end

-- flush a batch container into the DataModel; keeps each .Parent write small
-- weight: how many parts the instance holds (default 1); a batch is flushed at `limit` parts
local function flusher(target, prefix, limit)
	local n, batch, total = 0, nil, 0
	limit = limit or 300
	local f = {}
	function f.add(inst, weight)
		if not batch then
			batch = Instance.new("Model")
			batch.Name = prefix .. "_" .. (#target:GetChildren() + 1)
		end
		inst.Parent = batch
		n += weight or 1
		total += weight or 1
		if n >= limit then
			batch.Parent = target
			batch, n = nil, 0
			task.wait()
		end
	end
	function f.done()
		if batch then batch.Parent = target end
		task.wait()
		return total
	end
	return f
end

local MATS = {
	[1] = Enum.Material.LeafyGrass,
	[2] = Enum.Material.Water,
	[3] = Enum.Material.Ground,
	[4] = Enum.Material.Concrete,
	[5] = Enum.Material.Asphalt,
}

function setup(cfg)
	local old = workspace:FindFirstChild(ROOT_NAME)
	if old then old:Destroy() end
	task.wait()
	for _, n in ipairs({ "Roads", "RoadMarks", "Rails", "Water", "Buildings", "Fences", "Props", "Trees", "StreetTrees", "Signs" }) do sub(n) end
	-- base grass ground, tiled
	local tile = 64
	local cnt = 0
	for iz = 0, cfg.nz - 1, tile do
		for ix = 0, cfg.nx - 1, tile do
			local w = math.min(tile, cfg.nx - ix) * cfg.cell
			local h = math.min(tile, cfg.nz - iz) * cfg.cell
			Terrain:FillBlock(CFrame.new(cfg.gx0 + ix * cfg.cell + w / 2, -4, cfg.gz0 + iz * cfg.cell + h / 2),
				Vector3.new(w, 8, h), Enum.Material.Grass)
			cnt += 1
			task.wait()
		end
	end
	-- spawn on the street next to the village centre
	local sp = Instance.new("SpawnLocation")
	sp.Name = "TyarlevoSpawn"
	sp.Anchored = true
	sp.Size = Vector3.new(8, 1, 8)
	sp.CFrame = CFrame.new(cfg.spawn[1], GROUND_Y + 0.9, cfg.spawn[2])
	sp.Material = Enum.Material.SmoothPlastic
	sp.Color = Color3.fromRGB(255, 200, 60)
	sp.Parent = root()
	local oldSpawn = workspace:FindFirstChild("SpawnLocation")
	if oldSpawn and oldSpawn:IsA("SpawnLocation") then oldSpawn.Enabled = false end
	return "ground tiles " .. cnt .. ", spawn at " .. tostring(sp.Position)
end

function terrainRuns(gx0, gz0, cell, runs)
	for i, r in ipairs(runs) do
		local iz, ix, len, m = r[1], r[2], r[3], r[4]
		local w = len * cell
		Terrain:FillBlock(CFrame.new(gx0 + ix * cell + w / 2, -4, gz0 + iz * cell + cell / 2),
			Vector3.new(w, 8, cell), MATS[m])
		if i % 200 == 0 then task.wait() end
	end
	task.wait()
	return "terrain runs " .. #runs
end

-- top is measured from the rendered terrain surface (GROUND_Y)
local function segPart(x1, z1, x2, z2, width, top, thick, color, mat, extend)
	local dx, dz = x2 - x1, z2 - z1
	local len = math.sqrt(dx * dx + dz * dz)
	if len < 0.05 then return nil end
	local mid = Vector3.new((x1 + x2) / 2, GROUND_Y + top - thick / 2, (z1 + z2) / 2)
	local cf = CFrame.lookAt(mid, mid + Vector3.new(dx, 0, dz))
	return part("Part", Vector3.new(width, thick, len + (extend and width or 0)), cf, color, mat)
end

-- Repaint the ground layer under a segment with a material that has no grass
-- decoration, so grass blades do not grow through the part lying on top.
-- Same vertical extent as the ground fill, so the surface height does not change.
local function paintUnder(x1, z1, x2, z2, width, mat)
	local dx, dz = x2 - x1, z2 - z1
	local len = math.sqrt(dx * dx + dz * dz)
	if len < 0.05 then return end
	local mid = Vector3.new((x1 + x2) / 2, -4, (z1 + z2) / 2)
	Terrain:FillBlock(CFrame.lookAt(mid, mid + Vector3.new(dx, 0, dz)), Vector3.new(width, 8, len + width), mat)
end
local PAINT_MARGIN = 4 -- one voxel, so edge voxels under the part are repainted too

-- colour, material, shoulder extra width (studs), shoulder top y
local ROADCOL = {
	[0] = { Color3.fromRGB(45, 45, 50), Enum.Material.Asphalt, 6, 0.56 },
	[1] = { Color3.fromRGB(85, 85, 92), Enum.Material.Asphalt, 4, 0.53 },
	[2] = { Color3.fromRGB(175, 165, 145), Enum.Material.Pavement },
	[3] = { Color3.fromRGB(160, 125, 85), Enum.Material.Ground },
	[4] = { Color3.fromRGB(225, 205, 160), Enum.Material.Sand },
	-- looks taken from the OSM surface tag
	[5] = { Color3.fromRGB(112, 112, 118), Enum.Material.Asphalt },  -- paved driveway or footway
	[6] = { Color3.fromRGB(150, 136, 112), Enum.Material.Ground },   -- unpaved road
	[7] = { Color3.fromRGB(176, 162, 152), Enum.Material.Pavement }, -- paving stones
	[8] = { Color3.fromRGB(140, 128, 100), Enum.Material.Ground },   -- dirt or grass path
}
local SHOULDER = Color3.fromRGB(200, 190, 165)
local LINE = Color3.fromRGB(245, 245, 240)
-- terrain material painted under each road class
local ROADGROUND = {
	[0] = Enum.Material.Asphalt, Enum.Material.Asphalt, Enum.Material.Pavement, Enum.Material.Ground, Enum.Material.Sand,
	Enum.Material.Asphalt, Enum.Material.Ground, Enum.Material.Pavement, Enum.Material.Ground,
}
local DASH, DASH_LEN, DASH_START = 24, 9, 6

local function clearFolder(name)
	local f = sub(name)
	local kids = f:GetChildren()
	for i, c in ipairs(kids) do
		c:Destroy()
		if i % 10 == 0 then task.wait() end
	end
	task.wait()
	return f
end

-- row: x1, z1, x2, z2, width, top, class, dash phase, marking flags (1 centre dashes, 2 edge lines), look
function roads(rows)
	local fl = flusher(clearFolder("Roads"), "Roads")
	for i, r in ipairs(rows) do
		local x1, z1, x2, z2, w, top, col, phase, flags, look = table.unpack(r)
		look = look or col
		flags = flags or (col == 0 and 3 or 0)
		local c = ROADCOL[look]
		paintUnder(x1, z1, x2, z2, w + (c[3] or 0) + PAINT_MARGIN, ROADGROUND[look])
		if i % 200 == 0 then task.wait() end
		local p = segPart(x1, z1, x2, z2, w, top, 0.8, c[1], c[2], true)
		if p then
			p.Name = "Road"
			fl.add(p)
			if c[3] then
				local sh = segPart(x1, z1, x2, z2, w + c[3], c[4], 0.8, SHOULDER, Enum.Material.Pebble, true)
				sh.Name = "Shoulder"
				fl.add(sh)
			end
			local dx, dz = x2 - x1, z2 - z1
			local len = math.sqrt(dx * dx + dz * dz)
			local ux, uz = dx / len, dz / len
			if bit32.band(flags, 1) ~= 0 then
				-- dashes keep their rhythm along the whole street: phase is the distance already covered
				local d = DASH_START - (phase or 0)
				if d + DASH_LEN <= 0 then d += DASH end
				while d < len do
					local a, b = math.max(d, 0), math.min(d + DASH_LEN, len)
					if b - a > 1 then
						local l = segPart(x1 + ux * a, z1 + uz * a, x1 + ux * b, z1 + uz * b, 0.6, top + 0.04, 0.1, LINE, Enum.Material.SmoothPlastic, false)
						l.Name = "Marking"
						l.CanCollide = false
						l.CastShadow = false
						fl.add(l)
					end
					d += DASH
				end
			end
			if bit32.band(flags, 2) ~= 0 then
				for _, s in ipairs({ 1, -1 }) do
					local ox, oz = -uz * s * (w / 2 - 1), ux * s * (w / 2 - 1)
					local e = segPart(x1 + ox, z1 + oz, x2 + ox, z2 + oz, 0.4, top + 0.04, 0.1, LINE, Enum.Material.SmoothPlastic, false)
					if e then
						e.Name = "Marking"
						e.CanCollide = false
						e.CastShadow = false
						fl.add(e)
					end
				end
			end
		end
	end
	return "road parts " .. fl.done()
end

function rails(rows)
	local fl = flusher(clearFolder("Rails"), "Rails")
	local gauge = 1.435 * 3
	for _, r in ipairs(rows) do
		paintUnder(r[1], r[2], r[3], r[4], 12 + PAINT_MARGIN, Enum.Material.Slate)
		local bed = segPart(r[1], r[2], r[3], r[4], 12, 0.5, 1.0, Color3.fromRGB(105, 95, 85), Enum.Material.Slate, true)
		if bed then
			fl.add(bed)
			local dx, dz = r[3] - r[1], r[4] - r[2]
			local len = math.sqrt(dx * dx + dz * dz)
			local nx, nz = -dz / len * gauge / 2, dx / len * gauge / 2
			for _, s in ipairs({ 1, -1 }) do
				local rail = segPart(r[1] + nx * s, r[2] + nz * s, r[3] + nx * s, r[4] + nz * s, 0.4, 0.9, 0.4,
					Color3.fromRGB(70, 70, 75), Enum.Material.Metal, false)
				if rail then fl.add(rail) end
			end
		end
	end
	return "rail parts " .. fl.done()
end

function streams(rows)
	local fl = flusher(clearFolder("Water"), "Streams")
	for _, r in ipairs(rows) do
		paintUnder(r[1], r[2], r[3], r[4], r[5] + PAINT_MARGIN, Enum.Material.Mud)
		local p = segPart(r[1], r[2], r[3], r[4], r[5], 0.12, 0.3, Color3.fromRGB(70, 130, 190), Enum.Material.Glass, true)
		if p then
			p.Transparency = 0.15
			p.CanCollide = false
			fl.add(p)
		end
	end
	return "stream parts " .. fl.done()
end

-- Generic instancer for houses, fences and street furniture laid out by build.py (see luaout.py).
-- row: { x, z, yaw, modelName, { prim, ... } }
-- prim: { shape, x, y, z, sx, sy, sz, palette idx, material idx, flags, name idx [, ry [, rx]] }, 0-based indices
-- shape: 0 block, 1 wedge, 2 vertical cylinder, 3 ball; y is measured from the terrain surface
-- flags: 1 no collision, 2 no shadow, 4 glass (45% transparent), 8 mesh (60% transparent)
local PMAT = {
	Enum.Material.SmoothPlastic, Enum.Material.WoodPlanks, Enum.Material.Wood, Enum.Material.Brick, Enum.Material.Plaster,
	Enum.Material.Concrete, Enum.Material.Metal, Enum.Material.Slate, Enum.Material.RoofShingles, Enum.Material.ClayRoofTiles,
	Enum.Material.Glass, Enum.Material.Cobblestone, Enum.Material.Grass, Enum.Material.Neon, Enum.Material.Fabric,
}

function prims(folder, clear, pal, names, rows)
	local target = clear and clearFolder(folder) or sub(folder)
	local fl = flusher(target, folder, 1500)
	local colors = table.create(#pal)
	for i, c in ipairs(pal) do colors[i] = Color3.fromRGB(c[1], c[2], c[3]) end
	local smooth = Enum.SurfaceType.Smooth
	for _, r in ipairs(rows) do
		local base = CFrame.new(r[1], GROUND_Y, r[2]) * CFrame.Angles(0, r[3], 0)
		local m = Instance.new("Model")
		m.Name = r[4]
		local first
		for _, q in ipairs(r[5]) do
			local shape = q[1]
			local cf = base * CFrame.new(q[2], q[3], q[4])
			if q[12] then cf = cf * CFrame.Angles(0, q[12], 0) end
			if q[13] then cf = cf * CFrame.Angles(q[13], 0, 0) end
			local p = Instance.new(shape == 1 and "WedgePart" or "Part")
			local size = Vector3.new(q[5], q[6], q[7])
			if shape == 2 then
				p.Shape = Enum.PartType.Cylinder -- its axis is X: stand it upright
				size = Vector3.new(q[6], q[5], q[7])
				cf = cf * CFrame.Angles(0, 0, math.pi / 2)
			elseif shape == 3 then
				p.Shape = Enum.PartType.Ball
			end
			p.Anchored = true
			p.Size = size
			p.CFrame = cf
			p.Color = colors[q[8] + 1]
			p.Material = PMAT[q[9] + 1]
			p.TopSurface = smooth
			p.BottomSurface = smooth
			local f = q[10]
			if bit32.band(f, 1) ~= 0 then
				p.CanCollide = false
				p.CanTouch = false
				p.CanQuery = false
			end
			if bit32.band(f, 2) ~= 0 then p.CastShadow = false end
			if bit32.band(f, 4) ~= 0 then p.Transparency = 0.45 end
			if bit32.band(f, 8) ~= 0 then p.Transparency = 0.6 end
			p.Name = names[q[11] + 1]
			p.Parent = m
			first = first or p
		end
		m.PrimaryPart = first
		fl.add(m, #r[5])
	end
	return folder .. ": models " .. #rows .. ", parts " .. fl.done()
end

local LEAF = {
	[0] = Color3.fromRGB(60, 120, 55), Color3.fromRGB(75, 135, 60), Color3.fromRGB(50, 105, 60), Color3.fromRGB(90, 140, 70),
}

function trees(rows)
	local fl = flusher(sub("Trees"), "Trees")
	for _, r in ipairs(rows) do
		local x, z, s, c = r[1], r[2], r[3], r[4]
		local m = Instance.new("Model")
		m.Name = "Tree"
		local th = 10 * s
		local trunk = part("Part", Vector3.new(th, 1.6 * s, 1.6 * s), CFrame.new(x, GROUND_Y + th / 2, z) * CFrame.Angles(0, 0, math.pi / 2),
			Color3.fromRGB(105, 75, 50), Enum.Material.Wood)
		trunk.Shape = Enum.PartType.Cylinder
		trunk.Parent = m
		local crown = part("Part", Vector3.new(11 * s, 11 * s, 11 * s), CFrame.new(x, GROUND_Y + th + 3.5 * s, z), LEAF[c], Enum.Material.Grass)
		crown.Shape = Enum.PartType.Ball
		crown.CanCollide = false
		crown.Parent = m
		fl.add(m)
	end
	return "trees " .. fl.done()
end

-- static two-sided sign plate: does not turn to the camera
local function plateGui(plate, face, text, bg)
	local g = Instance.new("SurfaceGui")
	g.Face = face
	g.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
	g.PixelsPerStud = 50
	g.LightInfluence = 0.3
	g.MaxDistance = 600
	local f = Instance.new("Frame")
	f.Size = UDim2.fromScale(1, 1)
	f.BackgroundColor3 = bg
	f.BorderSizePixel = 0
	f.Parent = g
	local st = Instance.new("UIStroke")
	st.Color = Color3.new(1, 1, 1)
	st.Thickness = 6
	st.ApplyStrokeMode = Enum.ApplyStrokeMode.Border
	st.Parent = f
	local pad = Instance.new("UIPadding")
	pad.PaddingLeft = UDim.new(0, 14)
	pad.PaddingRight = UDim.new(0, 14)
	pad.PaddingTop = UDim.new(0, 10)
	pad.PaddingBottom = UDim.new(0, 10)
	pad.Parent = f
	local t = Instance.new("TextLabel")
	t.Size = UDim2.fromScale(1, 1)
	t.BackgroundTransparency = 1
	t.TextColor3 = Color3.new(1, 1, 1)
	t.TextScaled = true
	t.Font = Enum.Font.GothamBold
	t.Text = text
	t.Parent = f
	g.Parent = plate
end

local function signPlate(cf, text, bg)
	local len = math.clamp((utf8.len(text) or #text) * 0.9 + 2, 6, 30)
	local plate = part("Part", Vector3.new(len, 2.6, 0.3), cf, bg)
	plate.Name = "Plate"
	plateGui(plate, Enum.NormalId.Front, text, bg)
	plateGui(plate, Enum.NormalId.Back, text, bg)
	return plate
end

local STREET_BLUE = Color3.fromRGB(25, 75, 160)
local PLACE_GREEN = Color3.fromRGB(30, 110, 70)

function signs(streetRows, labelRows)
	local fl = flusher(clearFolder("Signs"), "Signs")
	for _, r in ipairs(streetRows) do
		local x, z, nx, nz, name = table.unpack(r)
		local m = Instance.new("Model")
		m.Name = name
		local pole = part("Part", Vector3.new(0.5, 9.4, 0.5), CFrame.new(x, GROUND_Y + 4.7, z), Color3.fromRGB(90, 90, 95), Enum.Material.Metal)
		pole.Name = "Pole"
		pole.Parent = m
		local pos = Vector3.new(x, GROUND_Y + 10.5, z)
		signPlate(CFrame.lookAt(pos, pos + Vector3.new(nx, 0, nz)), name, STREET_BLUE).Parent = m
		fl.add(m)
	end
	for _, r in ipairs(labelRows) do
		local x, y, z, a, name = table.unpack(r)
		local m = Instance.new("Model")
		m.Name = name
		local pos = Vector3.new(x, GROUND_Y + y, z)
		local cf = CFrame.lookAt(pos, pos + Vector3.new(math.sin(a), 0, math.cos(a)))
		signPlate(cf, name, PLACE_GREEN).Parent = m
		fl.add(m)
	end
	return "signs " .. fl.done()
end

function minimap(moduleSrc, clientSrc)
	local RS = game:GetService("ReplicatedStorage")
	local old = RS:FindFirstChild("TyarlevoMapData")
	if old then old:Destroy() end
	local ms = Instance.new("ModuleScript")
	ms.Name = "TyarlevoMapData"
	ms.Source = moduleSrc
	ms.Parent = RS
	local sps = game:GetService("StarterPlayer"):WaitForChild("StarterPlayerScripts")
	local oldc = sps:FindFirstChild("TyarlevoMinimap")
	if oldc then oldc:Destroy() end
	local ls = Instance.new("LocalScript")
	ls.Name = "TyarlevoMinimap"
	ls.Source = clientSrc
	ls.Parent = sps
	return "minimap data " .. #moduleSrc .. " chars, client " .. #clientSrc .. " chars"
end
