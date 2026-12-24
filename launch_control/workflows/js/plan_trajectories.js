// One parallel task per pitch-over angle. Each flies the whole mission ahead of time.
(function () {
  var tasks = [], inputs = {};
  for (var i = 0; i < $.angles.length; i++) {
    var ref = 'trajectory_' + (i + 1);
    tasks.push({ name: 'launch_try_trajectory', taskReferenceName: ref, type: 'SIMPLE' });
    inputs[ref] = { kickDeg: $.angles[i], payloadKg: $.payloadKg, latitude: $.latitude, targetKm: $.targetKm };
  }
  return { tasks: tasks, inputs: inputs };
})()
