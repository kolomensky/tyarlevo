local out = {"PlaceId=" .. game.PlaceId .. " GameId=" .. game.GameId .. " Name=" .. game.Name}
local t = workspace:FindFirstChild("Tyarlevo")
if t then
	for _, f in ipairs(t:GetChildren()) do
		local n = 0
		for _, d in ipairs(f:GetDescendants()) do if d:IsA("BasePart") then n += 1 end end
		table.insert(out, f.Name .. "=" .. n)
	end
else
	table.insert(out, "NO Tyarlevo folder")
end
local names = {}
for _, c in ipairs(workspace:GetChildren()) do table.insert(names, c.ClassName .. ":" .. c.Name) end
table.insert(out, "workspace: " .. table.concat(names, ", "))
return table.concat(out, "\n")
