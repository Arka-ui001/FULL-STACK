DELETE FROM transport WHERE driver_id IN (SELECT id FROM users WHERE role = 'DRIVER');
DELETE FROM driver_location;
UPDATE shipment SET assigned_driver_id = NULL;
DELETE FROM users WHERE role = 'DRIVER';
